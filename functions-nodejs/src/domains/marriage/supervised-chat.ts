import type { approvedPair } from "./pair-evidence";
import { z } from "zod";
import { HttpsError } from "firebase-functions/v2/https";

export const SUPERVISED_CHATS_COLLECTION = "SUPERVISED_CHATS";
export const SUPERVISED_CHAT_MESSAGES_SUBCOLLECTION = "MESSAGES";

type ApprovedPair = Awaited<ReturnType<typeof approvedPair>>;

const participant = z.string().trim().min(1).max(128).refine(id => !id.includes("/") && id !== "." && id !== "..");
const address = z.object({ matchedUserId: participant, revision: z.string().regex(/^[a-f0-9]{64}$/) });
const send = address.extend({
  message: z.string().trim().min(1).max(2000),
  idempotencyKey: z.string().uuid(),
}).strict();
const read = address.extend({
  userId: participant.optional(),
  limit: z.number().int().min(1).max(100).default(50),
}).strict();

export interface SupervisedChatAccessResult {
  chatId: string;
  participantIds: [string, string];
  waliIds: [string, string];
}

export interface SupervisedChatMessageWriteInput {
  senderUserId: string;
  matchedUserId: string;
  message: string;
  pair: ApprovedPair;
  timestamp: unknown;
}

export interface SupervisedChatMessageWriteResult extends SupervisedChatAccessResult {
  chatRecord: Record<string, unknown>;
  messageRecord: Record<string, unknown>;
  auditEvent: Record<string, unknown>;
}

export interface SupervisedChatMessageReadRecord {
  id: string;
  chatId: string;
  senderUserId: string;
  recipientUserId: string;
  body: string;
  createdAt: unknown;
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

export function parseSendSupervisedChatMessagePayload(data: unknown) {
  const input = send.safeParse(data);
  if (!input.success) throw new HttpsError("invalid-argument", "Invalid supervised message.");
  return input.data;
}

export function parseGetSupervisedChatMessagesPayload(data: unknown) {
  const input = read.safeParse(data);
  if (!input.success) throw new HttpsError("invalid-argument", "Invalid supervised conversation.");
  return input.data;
}

export function authorizeSupervisedChatAccess(pair: ApprovedPair): SupervisedChatAccessResult {
  const { a, b, decision, revision } = pair;
  if (decision?.revision !== revision || decision.closed ||
      !Array.isArray(decision.acceptedBy) || decision.acceptedBy.length !== 2 ||
      !Array.isArray(decision.approvedBy) || decision.approvedBy.length !== 2 ||
      !decision?.acceptedBy?.includes(a.uid) ||
      !decision?.acceptedBy?.includes(b.uid) || !decision?.approvedBy?.includes(a.wali) ||
      !decision?.approvedBy?.includes(b.wali) || new Set([a.uid, b.uid, a.wali, b.wali]).size !== 4) {
    throw new HttpsError("failed-precondition", "Supervised chat unavailable.");
  }
  return {
    chatId: "marriage_chat_" + revision,
    participantIds: [a.uid, b.uid].sort() as [string, string],
    waliIds: [a.wali, b.wali].sort() as [string, string],
  };
}

export function sanitizeSupervisedChatMessages(rawMessages: unknown[]): SupervisedChatMessageReadRecord[] {
  return rawMessages.flatMap((rawMessage) => {
    if (!rawMessage || typeof rawMessage !== "object" || Array.isArray(rawMessage)) {
      return [];
    }
    const message = rawMessage as Record<string, unknown>;
    const id = trimOptionalString(message.id);
    const chatId = trimOptionalString(message.chatId);
    const senderUserId = trimOptionalString(message.senderUserId);
    const recipientUserId = trimOptionalString(message.recipientUserId);
    const body = trimOptionalString(message.body);

    if (!id || !chatId || !senderUserId || !recipientUserId || !body || body.length > 2000 || !message.createdAt || message.waliVisible !== true) {
      return [];
    }

    return [{
      id,
      chatId,
      senderUserId,
      recipientUserId,
      body,
      createdAt: message.createdAt,
    }];
  });
}

export function buildSupervisedChatMessageWrite(input: SupervisedChatMessageWriteInput): SupervisedChatMessageWriteResult {
  const senderUserId = trimRequiredString(input.senderUserId, "senderUserId");
  const matchedUserId = trimRequiredString(input.matchedUserId, "matchedUserId");
  const message = trimRequiredString(input.message, "message");
  if (message.length > 2000) {
    throw new HttpsError("invalid-argument", "message must be at most 2000 characters.");
  }

  if (input.pair.a.uid !== senderUserId || input.pair.b.uid !== matchedUserId) {
    throw new HttpsError("permission-denied", "Participant mismatch.");
  }
  const access = authorizeSupervisedChatAccess(input.pair);
  const baseMetadata = {
    chatId: access.chatId,
    participantIds: access.participantIds,
    waliIds: access.waliIds,
    updatedAt: input.timestamp,
  };

  return {
    ...access,
    chatRecord: {
      ...baseMetadata,
      status: "active",
      supervision: "wali_supervised",
      lastMessageAt: input.timestamp,
      createdAt: input.timestamp,
    },
    messageRecord: {
      ...baseMetadata,
      senderUserId,
      recipientUserId: matchedUserId,
      body: message,
      waliVisible: true,
      createdAt: input.timestamp,
    },
    auditEvent: {
      type: "supervised_chat_message_sent",
      actorUserId: senderUserId,
      matchedUserId,
      chatId: access.chatId,
      waliIds: access.waliIds,
      createdAt: input.timestamp,
    },
  };
}
