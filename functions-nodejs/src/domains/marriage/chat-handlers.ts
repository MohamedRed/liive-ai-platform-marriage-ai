import { HttpsError, onCall } from "firebase-functions/v2/https";
import { logger } from "firebase-functions";
import * as admin from 'firebase-admin';
import { firestore } from "firebase-admin";
import { LEGACY_COLLECTIONS } from '@livve-1/database-types';
import { requireAuthenticatedUid } from "./request-validation";
import { authorizeSupervisedChatAccess, buildSupervisedChatMessageWrite, parseGetSupervisedChatMessagesPayload, parseSendSupervisedChatMessagePayload, sanitizeSupervisedChatMessages, SUPERVISED_CHAT_MESSAGES_SUBCOLLECTION, SUPERVISED_CHATS_COLLECTION } from "./supervised-chat";

export const sendSupervisedChatMessage = onCall(async (request) => {
  const senderUserId = requireAuthenticatedUid(request.auth);
  const { matchedUserId, message, idempotencyKey } = parseSendSupervisedChatMessagePayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    return await db.runTransaction(async (transaction) => {
      const requesterMatchRef = db.collection(LEGACY_COLLECTIONS.MATCHES).doc(senderUserId);
      const matchedUserMatchRef = db.collection(LEGACY_COLLECTIONS.MATCHES).doc(matchedUserId);
      const requesterMatchDoc = await transaction.get(requesterMatchRef);
      const matchedUserMatchDoc = await transaction.get(matchedUserMatchRef);

      const chatWrite = buildSupervisedChatMessageWrite({
        senderUserId,
        matchedUserId,
        message,
        requesterMatchDocument: requesterMatchDoc.exists ? requesterMatchDoc.data() : undefined,
        matchedUserMatchDocument: matchedUserMatchDoc.exists ? matchedUserMatchDoc.data() : undefined,
        timestamp,
        idempotencyKey,
      });

      const chatRef = db.collection(SUPERVISED_CHATS_COLLECTION).doc(chatWrite.chatId);
      const messageRef = chatRef.collection(SUPERVISED_CHAT_MESSAGES_SUBCOLLECTION).doc();
      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();

      transaction.set(chatRef, chatWrite.chatRecord, { merge: true });
      transaction.set(messageRef, {
        ...chatWrite.messageRecord,
        id: messageRef.id,
      });
      transaction.set(auditRef, {
        ...chatWrite.auditEvent,
        messageId: messageRef.id,
      });

      return {
        status: "sent",
        chatId: chatWrite.chatId,
        messageId: messageRef.id,
      };
    });
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error sending supervised chat message for ${senderUserId}/${matchedUserId}:`, error);
    throw new HttpsError("internal", "Failed to send supervised chat message");
  }
});

export const getSupervisedChatMessages = onCall(async (request) => {
  const requesterUserId = requireAuthenticatedUid(request.auth);
  const { matchedUserId, limit } = parseGetSupervisedChatMessagesPayload(request.data);
  const db = admin.firestore();

  try {
    const requesterMatchDoc = await db.collection(LEGACY_COLLECTIONS.MATCHES).doc(requesterUserId).get();
    const matchedUserMatchDoc = await db.collection(LEGACY_COLLECTIONS.MATCHES).doc(matchedUserId).get();
    const access = authorizeSupervisedChatAccess({
      requesterUserId,
      matchedUserId,
      requesterMatchDocument: requesterMatchDoc.exists ? requesterMatchDoc.data() : undefined,
      matchedUserMatchDocument: matchedUserMatchDoc.exists ? matchedUserMatchDoc.data() : undefined,
    });

    const messagesSnapshot = await db
      .collection(SUPERVISED_CHATS_COLLECTION)
      .doc(access.chatId)
      .collection(SUPERVISED_CHAT_MESSAGES_SUBCOLLECTION)
      .orderBy("createdAt", "desc")
      .limit(limit)
      .get();

    const rawMessages = messagesSnapshot.docs.map((doc) => ({
      id: doc.id,
      ...doc.data(),
    }));

    return {
      chatId: access.chatId,
      messages: sanitizeSupervisedChatMessages(rawMessages),
    };
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error reading supervised chat messages for ${requesterUserId}/${matchedUserId}:`, error);
    throw new HttpsError("internal", "Failed to read supervised chat messages");
  }
});
