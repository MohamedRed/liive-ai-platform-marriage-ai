import { HttpsError, onCall } from "firebase-functions/v2/https";
import { getFirestore, Timestamp } from "firebase-admin/firestore";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { requireAuthenticatedUid } from "./request-validation";
import { approvedPair, digest, unavailable } from "./pair-evidence";
import {
  authorizeSupervisedChatAccess, buildSupervisedChatMessageWrite, parseGetSupervisedChatMessagesPayload,
  parseSendSupervisedChatMessagePayload, sanitizeSupervisedChatMessages,
  SUPERVISED_CHAT_MESSAGES_SUBCOLLECTION, SUPERVISED_CHATS_COLLECTION,
} from "./supervised-chat";

export const sendSupervisedChatMessage = onCall(async request => {
  const senderUserId = requireAuthenticatedUid(request.auth);
  const { matchedUserId, revision, message, idempotencyKey } = parseSendSupervisedChatMessagePayload(request.data);
  const db = getFirestore();
  return db.runTransaction(async transaction => {
    const pair = await approvedPair(db, transaction, senderUserId, matchedUserId);
    if (pair.revision !== revision) throw unavailable();
    const chat = buildSupervisedChatMessageWrite({
      senderUserId, matchedUserId, message, pair, timestamp: Timestamp.now(),
    });
    const chatRef = db.collection(SUPERVISED_CHATS_COLLECTION).doc(chat.chatId);
    const messages = chatRef.collection(SUPERVISED_CHAT_MESSAGES_SUBCOLLECTION);
    const messageRef = messages.doc(digest(JSON.stringify([senderUserId, idempotencyKey])));
    const receipt = { status: "sent", chatId: chat.chatId, messageId: messageRef.id };
    const previous = await transaction.get(messageRef);
    if (previous.exists) {
      if (previous.get("senderUserId") !== senderUserId || previous.get("recipientUserId") !== matchedUserId ||
          previous.get("chatId") !== chat.chatId || previous.get("waliVisible") !== true) throw unavailable();
      if (previous.get("body") !== message) throw new HttpsError("already-exists", "Message changed.");
      return receipt;
    }
    const existing = await transaction.get(chatRef);
    transaction.set(chatRef, { ...chat.chatRecord, createdAt: existing.get("createdAt") ?? chat.chatRecord.createdAt },
      { merge: true });
    transaction.create(messageRef, { ...chat.messageRecord, id: messageRef.id });
    transaction.create(db.collection(collections.AUDIT_LOGS).doc(), { ...chat.auditEvent, messageId: messageRef.id });
    return receipt;
  });
});

export const getSupervisedChatMessages = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  const { matchedUserId, revision, limit, userId = uid } = parseGetSupervisedChatMessagesPayload(request.data);
  const db = getFirestore();
  return db.runTransaction(async transaction => {
    const pair = await approvedPair(db, transaction, userId, matchedUserId);
    if (pair.revision !== revision || (uid !== userId && uid !== pair.a.wali)) throw unavailable();
    const { chatId } = authorizeSupervisedChatAccess(pair);
    const snapshot = await transaction.get(db.collection(SUPERVISED_CHATS_COLLECTION).doc(chatId)
      .collection(SUPERVISED_CHAT_MESSAGES_SUBCOLLECTION).orderBy("createdAt", "desc").limit(limit));
    const rawMessages = snapshot.docs.map(doc => ({ ...doc.data(), id: doc.id }));
    const messages = sanitizeSupervisedChatMessages(rawMessages).flatMap(row => {
      const fromParticipant = row.senderUserId === userId && row.recipientUserId === matchedUserId;
      const fromOther = row.senderUserId === matchedUserId && row.recipientUserId === userId;
      if (row.chatId !== chatId || !(fromParticipant || fromOther)) return [];
      return [{ id: row.id, body: row.body, fromParticipant }];
    });
    return { chatId, messages: messages.reverse() };
  }, { readOnly: true });
});
