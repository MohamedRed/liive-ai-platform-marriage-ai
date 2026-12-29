import type { currentPair } from "./pair-evidence";
import { HttpsError } from "firebase-functions/v2/https";

export const MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX_COLLECTION = "MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX";

const MAX_STATE_CHANGE_REASON_LENGTH = 500;
const MAX_IDEMPOTENCY_KEY_LENGTH = 128;

export interface AcceptMatchPayload {
  matchedUserId: string;
  notifyWali: boolean;
  revision: string;
  idempotencyKey?: string;
}

export interface DeclineMatchPayload {
  matchedUserId: string;
  revision: string;
  reason?: string;
  idempotencyKey?: string;
}

export interface UnmatchPayload {
  matchedUserId: string;
  revision: string;
  reason?: string;
  idempotencyKey?: string;
}

function trimOptionalString(value: unknown): string | undefined {
  if (typeof value !== "string") {
    return undefined;
  }
  const trimmed = value.trim();
  return trimmed || undefined;
}

function trimRequiredString(value: unknown, fieldName: string): string {
  const trimmed = trimOptionalString(value);
  if (!trimmed) {
    throw new HttpsError("invalid-argument", `${fieldName} is required.`);
  }
  return trimmed;
}

function boundedOptionalString(value: unknown, fieldName: string, maxLength: number): string | undefined {
  const trimmed = trimOptionalString(value);
  if (!trimmed) {
    return undefined;
  }
  if (trimmed.length > maxLength) {
    throw new HttpsError("invalid-argument", `${fieldName} must be ${maxLength} characters or fewer.`);
  }
  return trimmed;
}

function requireRevision(value: unknown): string {
  if (typeof value !== "string" || !/^[a-f0-9]{64}$/.test(value)) {
    throw new HttpsError("invalid-argument", "A current proposal is required.");
  }
  return value;
}

export function parseAcceptMatchPayload(data: unknown): AcceptMatchPayload {
  if (!data || typeof data !== "object") {
    throw new HttpsError("invalid-argument", "Match acceptance payload is required.");
  }

  const payload = data as Record<string, unknown>;
  const notifyWali = payload.notifyWali ?? true;
  if (typeof notifyWali !== "boolean") {
    throw new HttpsError("invalid-argument", "notifyWali must be a boolean when provided.");
  }

  return {
    revision: requireRevision(payload.revision),
    matchedUserId: trimRequiredString(payload.matchedUserId, "matchedUserId"),
    notifyWali,
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function parseDeclineMatchPayload(data: unknown): DeclineMatchPayload {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new HttpsError("invalid-argument", "Match decline payload is required.");
  }

  const payload = data as Record<string, unknown>;
  return {
    revision: requireRevision(payload.revision),
    matchedUserId: trimRequiredString(payload.matchedUserId, "matchedUserId"),
    reason: boundedOptionalString(payload.reason, "reason", MAX_STATE_CHANGE_REASON_LENGTH),
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function parseUnmatchPayload(data: unknown): UnmatchPayload {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new HttpsError("invalid-argument", "Unmatch payload is required.");
  }

  const payload = data as Record<string, unknown>;
  return {
    revision: requireRevision(payload.revision),
    matchedUserId: trimRequiredString(payload.matchedUserId, "matchedUserId"),
    reason: boundedOptionalString(payload.reason, "reason", MAX_STATE_CHANGE_REASON_LENGTH),
    idempotencyKey: boundedOptionalString(payload.idempotencyKey, "idempotencyKey", MAX_IDEMPOTENCY_KEY_LENGTH),
  };
}

export function nextAcceptance(pair: Pick<Awaited<ReturnType<typeof currentPair>>,
  "a" | "b" | "decision" | "revision">, notifyWali: boolean) {
  const { a, b, revision, decision } = pair;
  return {
    members: [a.uid, b.uid].sort(), revision,
    acceptedBy: [a.uid, ...(decision?.acceptedBy.includes(b.uid) ? [b.uid] : [])].sort(),
    notify: [...(notifyWali ? [a.uid] : []), ...(decision?.notify.includes(b.uid) ? [b.uid] : [])],
    walis: [a.wali, b.wali].sort(), approvedBy: [],
  };
}
