import { validId } from "./pair-evidence";
import { HttpsError } from "firebase-functions/v2/https";
import {
  AcknowledgeMarriageWarningPayload, MarriageSafetyEscalationResolutionWrite,
  MarriageSafetyEscalationResolutionWriteInput, MarriageSafetyReportReviewWrite, MarriageSafetyReportReviewWriteInput,
  MarriageSafetyWarningAcknowledgementWrite, MarriageSafetyWarningAcknowledgementWriteInput,
  ModeratorAuthLike, ResolveMarriageEscalationPayload, ReviewMarriageReportPayload,
  boundedOptionalString, trimOptionalString, trimRequiredString,
} from "./safety-contracts";

const MAX_MODERATOR_NOTE_LENGTH = 2000;
const MAX_IDEMPOTENCY_KEY_LENGTH = 128;

const REPORT_REVIEW_STATUSES = new Set([
  "under_review",
  "resolved",
  "dismissed",
  "escalated",
]);

const REPORT_RESOLUTIONS = new Set([
  "no_action",
  "user_warned",
  "profile_suspended",
  "escalated",
  "other",
]);

const ESCALATION_RESOLUTION_STATUSES = new Set([
  "resolved",
  "dismissed",
]);

function documentId(value: unknown, key: string): string {
  const id = trimRequiredString(value, key);
  if (!validId(id)) throw new HttpsError("invalid-argument", "Invalid document reference.");
  return id;
}

function objectRecord(value: unknown): Record<string, unknown> | undefined {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return undefined;
  }
  return value as Record<string, unknown>;
}

function stringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

export function requireMarriageSafetyModerator(auth: ModeratorAuthLike | null | undefined): string {
  const uid = trimOptionalString(auth?.uid);
  if (!uid) {
    throw new HttpsError("unauthenticated", "Authentication is required to review marriage safety reports.");
  }

  const token = objectRecord(auth?.token) ?? {};
  const roles = stringArray(token.roles);
  const hasModeratorClaim = token.admin === true ||
    token.moderator === true ||
    token.marriageModerator === true ||
    token.marriage_moderator === true ||
    roles.includes("admin") ||
    roles.includes("moderator") ||
    roles.includes("marriage_moderator");

  if (!hasModeratorClaim) {
    throw new HttpsError("permission-denied", "A marriage safety moderator role is required.");
  }

  return uid;
}

export function parseReviewMarriageReportPayload(data: unknown): ReviewMarriageReportPayload {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new HttpsError("invalid-argument", "Report review payload is required.");
  }

  const payload = data as Record<string, unknown>;
  const status = trimOptionalString(payload.status) ?? "under_review";
  if (!REPORT_REVIEW_STATUSES.has(status)) {
    throw new HttpsError("invalid-argument", "status is not supported.");
  }

  const resolution = boundedOptionalString(payload.resolution, "resolution", 64);
  if (resolution && (!REPORT_RESOLUTIONS.has(resolution) ||
      (["profile_suspended", "user_warned"].includes(resolution) && status !== "resolved"))) {
    throw new HttpsError("invalid-argument", "resolution is not supported.");
  }

  return {
    reportId: documentId(payload.reportId, "reportId"),
    status,
    ...(resolution ? { resolution } : {}),
    moderatorNote: boundedOptionalString(payload.moderatorNote, "moderatorNote", MAX_MODERATOR_NOTE_LENGTH),
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function parseResolveMarriageEscalationPayload(data: unknown): ResolveMarriageEscalationPayload {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new HttpsError("invalid-argument", "Escalation resolution payload is required.");
  }

  const payload = data as Record<string, unknown>;
  const status = trimRequiredString(payload.status, "status");
  if (!ESCALATION_RESOLUTION_STATUSES.has(status)) {
    throw new HttpsError("invalid-argument", "status is not supported.");
  }

  return {
    escalationId: documentId(payload.escalationId, "escalationId"),
    status,
    resolution: trimRequiredString(payload.resolution, "resolution"),
    moderatorNote: boundedOptionalString(payload.moderatorNote, "moderatorNote", MAX_MODERATOR_NOTE_LENGTH),
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function parseAcknowledgeMarriageWarningPayload(data: unknown): AcknowledgeMarriageWarningPayload {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new HttpsError("invalid-argument", "Warning acknowledgement payload is required.");
  }

  const payload = data as Record<string, unknown>;
  return {
    warningId: documentId(payload.warningId, "warningId"),
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function buildMarriageSafetyReportReviewWrite(
  input: MarriageSafetyReportReviewWriteInput,
): MarriageSafetyReportReviewWrite {
  const moderatorUserId = trimRequiredString(input.moderatorUserId, "moderatorUserId");
  const payload = parseReviewMarriageReportPayload(input.payload);
  const reporterUserId = trimOptionalString(input.existingReport.reporterUserId);
  const targetUserId = trimOptionalString(input.existingReport.targetUserId);
  if (targetUserId && !validId(targetUserId)) throw new HttpsError("failed-precondition", "Invalid report.");
  const category = trimOptionalString(input.existingReport.category);

  const reportUpdate = {
    status: payload.status,
    ...(payload.resolution ? { resolution: payload.resolution } : {}),
    ...(payload.moderatorNote ? { moderatorNote: payload.moderatorNote } : {}),
    ...(payload.idempotencyKey ? { idempotencyKey: payload.idempotencyKey } : {}),
    reviewedBy: moderatorUserId,
    reviewedAt: input.timestamp,
    updatedAt: input.timestamp,
  };
  const targetUserUpdate = payload.resolution === "profile_suspended" && targetUserId ? {
    status: "suspended",
    accountStatus: "suspended",
    safety: {
      moderationStatus: "suspended",
      suspendedBy: moderatorUserId,
      suspensionReportId: payload.reportId,
      suspendedAt: input.timestamp,
    },
    updatedAt: input.timestamp,
  } : undefined;
  const escalationRecord = (payload.status === "escalated" || payload.resolution === "escalated") ? {
    reportId: payload.reportId,
    ...(reporterUserId ? { reporterUserId } : {}),
    ...(targetUserId ? { targetUserId } : {}),
    ...(category ? { category } : {}),
    status: "open",
    priority: "high",
    escalatedBy: moderatorUserId,
    ...(payload.idempotencyKey ? { idempotencyKey: payload.idempotencyKey } : {}),
    createdAt: input.timestamp,
    updatedAt: input.timestamp,
  } : undefined;
  const warningRecord = payload.resolution === "user_warned" && targetUserId ? {
    reportId: payload.reportId,
    ...(reporterUserId ? { reporterUserId } : {}),
    targetUserId,
    ...(category ? { category } : {}),
    status: "active",
    warningType: "report_resolution",
    warnedBy: moderatorUserId,
    ...(payload.idempotencyKey ? { idempotencyKey: payload.idempotencyKey } : {}),
    createdAt: input.timestamp,
    updatedAt: input.timestamp,
  } : undefined;

  return {
    reportUpdate,
    ...(targetUserId && targetUserUpdate ? { targetUserId, targetUserUpdate } : {}),
    ...(escalationRecord ? { escalationRecord } : {}),
    ...(warningRecord ? { warningRecord } : {}),
    auditEvent: {
      type: "marriage_report_reviewed",
      moderatorUserId,
      reportId: payload.reportId,
      ...(reporterUserId ? { reporterUserId } : {}),
      ...(targetUserId ? { targetUserId } : {}),
      ...(category ? { category } : {}),
      status: payload.status,
      ...(payload.resolution ? { resolution: payload.resolution } : {}),
      createdAt: input.timestamp,
    },
  };
}

export function buildMarriageSafetyEscalationResolutionWrite(
  input: MarriageSafetyEscalationResolutionWriteInput,
): MarriageSafetyEscalationResolutionWrite {
  const moderatorUserId = trimRequiredString(input.moderatorUserId, "moderatorUserId");
  const payload = parseResolveMarriageEscalationPayload(input.payload);
  const reportId = trimOptionalString(input.existingEscalation.reportId);
  const targetUserId = trimOptionalString(input.existingEscalation.targetUserId);
  const category = trimOptionalString(input.existingEscalation.category);

  return {
    escalationUpdate: {
      status: payload.status,
      resolution: payload.resolution,
      ...(payload.moderatorNote ? { moderatorNote: payload.moderatorNote } : {}),
      ...(payload.idempotencyKey ? { idempotencyKey: payload.idempotencyKey } : {}),
      resolvedBy: moderatorUserId,
      resolvedAt: input.timestamp,
      updatedAt: input.timestamp,
    },
    auditEvent: {
      type: "marriage_escalation_resolved",
      moderatorUserId,
      escalationId: payload.escalationId,
      ...(reportId ? { reportId } : {}),
      ...(targetUserId ? { targetUserId } : {}),
      ...(category ? { category } : {}),
      status: payload.status,
      createdAt: input.timestamp,
    },
  };
}

export function buildMarriageSafetyWarningAcknowledgementWrite(
  input: MarriageSafetyWarningAcknowledgementWriteInput,
): MarriageSafetyWarningAcknowledgementWrite {
  const actorUserId = trimRequiredString(input.actorUserId, "actorUserId");
  const payload = parseAcknowledgeMarriageWarningPayload(input.payload);
  const targetUserId = trimRequiredString(input.existingWarning.targetUserId, "targetUserId");
  if (actorUserId !== targetUserId) {
    throw new HttpsError("permission-denied", "Only the warned user can acknowledge this warning.");
  }

  const reportId = trimOptionalString(input.existingWarning.reportId);
  const category = trimOptionalString(input.existingWarning.category);

  return {
    warningUpdate: {
      status: "acknowledged",
      acknowledgedBy: actorUserId,
      acknowledgedAt: input.timestamp,
      updatedAt: input.timestamp,
      ...(payload.idempotencyKey ? { idempotencyKey: payload.idempotencyKey } : {}),
    },
    auditEvent: {
      type: "marriage_warning_acknowledged",
      actorUserId,
      warningId: payload.warningId,
      ...(reportId ? { reportId } : {}),
      targetUserId,
      ...(category ? { category } : {}),
      createdAt: input.timestamp,
    },
  };
}
