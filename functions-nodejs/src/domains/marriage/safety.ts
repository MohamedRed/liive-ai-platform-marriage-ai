import { HttpsError } from "firebase-functions/v2/https";
import { digest, validId } from "./pair-evidence";
import {
  BlockMarriageUserPayload, MarriageSafetyBlockWrite, MarriageSafetyReportWrite, MarriageSafetyWriteInput,
  ReportMarriageUserPayload, boundedOptionalString, trimOptionalString, trimRequiredString,
} from "./safety-contracts";

export type * from "./safety-contracts";
export * from "./safety-moderation";

export const USER_SAFETY_BLOCKS_COLLECTION = "USER_SAFETY_BLOCKS";
export const USER_SAFETY_REPORTS_COLLECTION = "USER_SAFETY_REPORTS";
export const USER_SAFETY_ESCALATIONS_COLLECTION = "USER_SAFETY_ESCALATIONS";
export const USER_SAFETY_WARNINGS_COLLECTION = "USER_SAFETY_WARNINGS";

const MAX_BLOCK_REASON_LENGTH = 500;
const MAX_REPORT_DESCRIPTION_LENGTH = 2000;
const MAX_IDEMPOTENCY_KEY_LENGTH = 128;

const REPORT_CATEGORIES = new Set([
  "harassment",
  "inappropriate",
  "fake_profile",
  "safety_concern",
  "spam",
  "other",
]);

function canonicalActorTarget(actorUserId: unknown, targetUserId: unknown): { actorUserId: string; targetUserId: string } {
  const actor = trimRequiredString(actorUserId, "actorUserId");
  const target = trimRequiredString(targetUserId, "targetUserId");
  if (!validId(actor) || !validId(target) || actor === target) {
    throw new HttpsError("invalid-argument", "A valid, distinct target is required.");
  }
  return { actorUserId: actor, targetUserId: target };
}

export function parseBlockMarriageUserPayload(data: unknown): BlockMarriageUserPayload {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new HttpsError("invalid-argument", "Block user payload is required.");
  }

  const payload = data as Record<string, unknown>;
  return {
    targetUserId: trimRequiredString(payload.targetUserId, "targetUserId"),
    reason: boundedOptionalString(payload.reason, "reason", MAX_BLOCK_REASON_LENGTH),
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function parseReportMarriageUserPayload(data: unknown): ReportMarriageUserPayload {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new HttpsError("invalid-argument", "Report user payload is required.");
  }

  const payload = data as Record<string, unknown>;
  const category = trimOptionalString(payload.category) ?? "other";
  if (!REPORT_CATEGORIES.has(category)) {
    throw new HttpsError("invalid-argument", "category is not supported.");
  }

  return {
    targetUserId: trimRequiredString(payload.targetUserId, "targetUserId"),
    category,
    description: boundedOptionalString(payload.description, "description", MAX_REPORT_DESCRIPTION_LENGTH),
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function buildMarriageSafetyBlockWrite(
  input: MarriageSafetyWriteInput<BlockMarriageUserPayload>,
): MarriageSafetyBlockWrite {
  const { actorUserId, targetUserId } = canonicalActorTarget(input.actorUserId, input.payload.targetUserId);
  const reason = boundedOptionalString(input.payload.reason, "reason", MAX_BLOCK_REASON_LENGTH);
  const idempotencyKey = boundedOptionalString(input.payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH);
  const blockId = digest(JSON.stringify([actorUserId, targetUserId]));

  return {
    blockId,
    blockRecord: {
      actorUserId,
      targetUserId,
      status: "active",
      ...(reason ? { reason } : {}),
      ...(idempotencyKey ? { idempotencyKey } : {}),
      createdAt: input.timestamp,
      updatedAt: input.timestamp,
    },
    auditEvent: {
      type: "marriage_user_blocked",
      actorUserId,
      targetUserId,
      createdAt: input.timestamp,
    },
  };
}

export function buildMarriageSafetyReportWrite(
  input: MarriageSafetyWriteInput<ReportMarriageUserPayload>,
): MarriageSafetyReportWrite {
  const { actorUserId, targetUserId } = canonicalActorTarget(input.actorUserId, input.payload.targetUserId);
  const category = trimOptionalString(input.payload.category) ?? "other";
  if (!REPORT_CATEGORIES.has(category)) {
    throw new HttpsError("invalid-argument", "category is not supported.");
  }
  const description = boundedOptionalString(input.payload.description, "description", MAX_REPORT_DESCRIPTION_LENGTH);
  const idempotencyKey = boundedOptionalString(input.payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH);

  return {
    reportRecord: {
      reporterUserId: actorUserId,
      targetUserId,
      category,
      ...(description ? { description } : {}),
      status: "pending_review",
      ...(idempotencyKey ? { idempotencyKey } : {}),
      createdAt: input.timestamp,
      updatedAt: input.timestamp,
    },
    auditEvent: {
      type: "marriage_user_reported",
      actorUserId,
      targetUserId,
      category,
      createdAt: input.timestamp,
    },
  };
}
