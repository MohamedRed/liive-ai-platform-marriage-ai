import { HttpsError } from "firebase-functions/v2/https";

export interface BlockMarriageUserPayload {
  targetUserId: string;
  reason?: string;
  idempotencyKey?: string;
}

export interface ReportMarriageUserPayload {
  targetUserId: string;
  category: string;
  description?: string;
  idempotencyKey?: string;
}

export interface ReviewMarriageReportPayload {
  reportId: string;
  status: string;
  resolution?: string;
  moderatorNote?: string;
  idempotencyKey?: string;
}

export interface ResolveMarriageEscalationPayload {
  escalationId: string;
  status: string;
  resolution: string;
  moderatorNote?: string;
  idempotencyKey?: string;
}

export interface AcknowledgeMarriageWarningPayload {
  warningId: string;
  idempotencyKey?: string;
}

export interface ModeratorAuthLike {
  uid?: unknown;
  token?: unknown;
}

export interface MarriageSafetyWriteInput<TPayload> {
  actorUserId: string;
  payload: TPayload;
  timestamp: unknown;
}

export interface MarriageSafetyBlockWrite {
  blockId: string;
  blockRecord: Record<string, unknown>;
  auditEvent: Record<string, unknown>;
}

export interface MarriageSafetyReportWrite {
  reportRecord: Record<string, unknown>;
  auditEvent: Record<string, unknown>;
}

export interface MarriageSafetyReportReviewWriteInput {
  moderatorUserId: string;
  payload: ReviewMarriageReportPayload;
  existingReport: Record<string, unknown>;
  timestamp: unknown;
}

export interface MarriageSafetyEscalationResolutionWriteInput {
  moderatorUserId: string;
  payload: ResolveMarriageEscalationPayload;
  existingEscalation: Record<string, unknown>;
  timestamp: unknown;
}

export interface MarriageSafetyWarningAcknowledgementWriteInput {
  actorUserId: string;
  payload: AcknowledgeMarriageWarningPayload;
  existingWarning: Record<string, unknown>;
  timestamp: unknown;
}

export interface MarriageSafetyReportReviewWrite {
  reportUpdate: Record<string, unknown>;
  auditEvent: Record<string, unknown>;
  targetUserId?: string;
  targetUserUpdate?: Record<string, unknown>;
  escalationRecord?: Record<string, unknown>;
  warningRecord?: Record<string, unknown>;
}

export interface MarriageSafetyEscalationResolutionWrite {
  escalationUpdate: Record<string, unknown>;
  auditEvent: Record<string, unknown>;
}

export interface MarriageSafetyWarningAcknowledgementWrite {
  warningUpdate: Record<string, unknown>;
  auditEvent: Record<string, unknown>;
}

export function trimOptionalString(value: unknown): string | undefined {
  if (typeof value !== "string") {
    return undefined;
  }
  const trimmed = value.trim();
  return trimmed || undefined;
}

export function trimRequiredString(value: unknown, fieldName: string): string {
  const trimmed = trimOptionalString(value);
  if (!trimmed) {
    throw new HttpsError("invalid-argument", `${fieldName} is required.`);
  }
  return trimmed;
}

export function boundedOptionalString(value: unknown, fieldName: string, maxLength: number): string | undefined {
  const trimmed = trimOptionalString(value);
  if (!trimmed) {
    return undefined;
  }
  if (trimmed.length > maxLength) {
    throw new HttpsError("invalid-argument", `${fieldName} must be ${maxLength} characters or fewer.`);
  }
  return trimmed;
}
