import { HttpsError } from "firebase-functions/v2/https";
import {
  authorizeSupervisedChatAccess,
  buildSupervisedChatMessageWrite,
  parseGetSupervisedChatMessagesPayload,
  parseSendSupervisedChatMessagePayload,
  sanitizeSupervisedChatMessages,
  SUPERVISED_CHATS_COLLECTION,
} from "../domains/marriage/supervised-chat";

describe("supervised chat authorization", () => {
  const timestamp = { seconds: 123, nanoseconds: 456 };

  const revision = "b".repeat(64);
  const idempotencyKey = "f045442e-c7c0-4a79-8671-c0e35633cb53";
  const pair = {
    a: { uid: "user-1", wali: "wali-1", stamp: "a", excluded: [] },
    b: { uid: "user-2", wali: "wali-2", stamp: "b", excluded: [] },
    decision: { acceptedBy: ["user-1", "user-2"], approvedBy: ["wali-1", "wali-2"], revision: "current" },
    ref: {} as never, revision: "current",
  };

  it("parses and canonicalizes send-message payloads", () => {
    expect(parseSendSupervisedChatMessagePayload({
      matchedUserId: " user-2 ",
      message: "  Assalamu alaikum  ",
      idempotencyKey, revision,
    })).toEqual({
      matchedUserId: "user-2",
      message: "Assalamu alaikum",
      idempotencyKey, revision,
    });
  });

  it("rejects malformed send-message payloads", () => {
    for (const payload of [undefined, null, {}, { matchedUserId: "" }, { matchedUserId: "user-2", message: "" }, { matchedUserId: "user-2", message: "x".repeat(2001) }]) {
      expect(() => parseSendSupervisedChatMessagePayload(payload)).toThrow(HttpsError);
    }
  });

  it("requires the current address, forbids impersonation and limits retry keys", () => {
    const valid = { matchedUserId: "user-2", message: "Hello", revision, idempotencyKey };
    for (const change of [{ revision: undefined }, { revision: "old" }, { userId: "user-1" },
      { idempotencyKey: "private text" }, { idempotencyKey: undefined }, { message: " " },
      { message: "😀".repeat(1001) }, { matchedUserId: "bad/path" }]) {
      expect(() => parseSendSupervisedChatMessagePayload({ ...valid, ...change })).toThrow(HttpsError);
    }
    for (const change of [{ revision: null }, { userId: [] }, { limit: 0 }, { limit: 101 }, { unexpected: true }]) {
      expect(() => parseGetSupervisedChatMessagesPayload({ revision, matchedUserId: "u", ...change })).toThrow(HttpsError);
    }
  });

  it("requires reciprocal acceptance, distinct walis and both current approvals", () => {
    for (const change of [{ approvedBy: [] }, { approvedBy: ["wali-1"] }, { acceptedBy: ["user-2"] },
      { revision: "past" }, { approvedBy: "wali-1 wali-2" }, { closed: "blocked" },
      { acceptedBy: ["user-1", "user-2", "user-3"] }]) {
      expect(() => authorizeSupervisedChatAccess({ ...pair, decision: { ...pair.decision, ...change } }))
        .toThrow(HttpsError);
    }
    expect(() => authorizeSupervisedChatAccess({ ...pair, b: { ...pair.b, wali: "wali-1" } }))
      .toThrow(HttpsError);
  });

  it("builds deterministic chat, message, and audit records for authorized messages", () => {
    const result = buildSupervisedChatMessageWrite({
      senderUserId: " user-1 ",
      matchedUserId: " user-2 ",
      message: " Assalamu alaikum ",
      pair,
      timestamp,
    });

    expect(SUPERVISED_CHATS_COLLECTION).toBe("SUPERVISED_CHATS");
    expect(result.chatId).toBe("marriage_chat_current");
    expect(result.chatRecord).toMatchObject({
      participantIds: ["user-1", "user-2"],
      waliIds: ["wali-1", "wali-2"],
      status: "active",
      supervision: "wali_supervised",
    });
    expect(result.messageRecord).toMatchObject({
      chatId: "marriage_chat_current",
      senderUserId: "user-1",
      recipientUserId: "user-2",
      body: "Assalamu alaikum",
      waliVisible: true,
    });
    expect(result.auditEvent).not.toHaveProperty("idempotencyKey");
    expect(result.auditEvent).not.toHaveProperty("body");
    expect(result.auditEvent).toMatchObject({
      type: "supervised_chat_message_sent",
      actorUserId: "user-1",
      matchedUserId: "user-2",
      chatId: "marriage_chat_current",
      waliIds: ["wali-1", "wali-2"],
    });
  });

  it("parses supervised-chat read payloads with bounded limits", () => {
    expect(parseGetSupervisedChatMessagesPayload({ revision, matchedUserId: " user-2 ", limit: 75 })).toEqual({
      matchedUserId: "user-2",
      revision, limit: 75,
    });
    expect(parseGetSupervisedChatMessagesPayload({ revision, matchedUserId: "user-2" })).toEqual({
      matchedUserId: "user-2",
      revision, limit: 50,
    });

    for (const payload of [undefined, {}, { matchedUserId: "" }, { matchedUserId: "user-2", limit: 0 }, { matchedUserId: "user-2", limit: 101 }]) {
      expect(() => parseGetSupervisedChatMessagesPayload(payload)).toThrow(HttpsError);
    }
  });

  it("authorizes supervised-chat reads only after reciprocal wali-gated match state", () => {
    const access = authorizeSupervisedChatAccess(pair);
    expect(access).toEqual({
      chatId: "marriage_chat_current",
      participantIds: ["user-1", "user-2"],
      waliIds: ["wali-1", "wali-2"],
    });
  });

  it("sanitizes supervised-chat message reads without leaking internal fields", () => {
    const messages = sanitizeSupervisedChatMessages([
      {
        id: "message-1",
        chatId: "marriage_chat_current",
        senderUserId: "user-1",
        recipientUserId: "user-2",
        body: "Assalamu alaikum",
        createdAt: timestamp,
        waliVisible: true, idempotencyKey: "send-1",
        waliIds: ["wali-1", "wali-2"],
      },
      {
        id: "message-2",
        chatId: "marriage_chat_current",
        senderUserId: "user-2",
        recipientUserId: "user-1",
        body: "Wa alaikum assalam",
        createdAt: timestamp, waliVisible: true,
      },
      { id: "bad-message", body: 123 },
    ]);

    expect(messages).toEqual([
      {
        id: "message-1",
        chatId: "marriage_chat_current",
        senderUserId: "user-1",
        recipientUserId: "user-2",
        body: "Assalamu alaikum",
        createdAt: timestamp,
      },
      {
        id: "message-2",
        chatId: "marriage_chat_current",
        senderUserId: "user-2",
        recipientUserId: "user-1",
        body: "Wa alaikum assalam",
        createdAt: timestamp,
      },
    ]);
    expect(messages[0]).not.toHaveProperty("idempotencyKey");
    expect(messages[0]).not.toHaveProperty("waliIds");
  });
});
