import { HttpsError, onCall } from "firebase-functions/v2/https";
import { logger } from "firebase-functions";
import * as admin from 'firebase-admin';
import { firestore } from "firebase-admin";
import { LEGACY_COLLECTIONS } from '@livve-1/database-types';
import { buildAcceptedMatchUpdate, buildDeclinedMatchUpdate, buildUnmatchedMatchUpdate, MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX_COLLECTION, parseAcceptMatchPayload, parseDeclineMatchPayload, parseUnmatchPayload } from "./match-acceptance";
import { requireAuthenticatedUid } from "./request-validation";

export const acceptMatch = onCall(async (request) => {
  const userID = requireAuthenticatedUid(request.auth);
  const { matchedUserId, notifyWali, idempotencyKey } = parseAcceptMatchPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    const waliSnapshot = await db
      .collection(LEGACY_COLLECTIONS.USER_WALI_RELATION_VERIFICATIONS)
      .where("userId", "==", userID)
      .where("status", "==", "verified")
      .limit(1)
      .get();
    const waliRelation = waliSnapshot.docs[0]?.data();

    if (!waliRelation) {
      throw new HttpsError("failed-precondition", "A verified wali relationship is required before accepting a match.");
    }

    return await db.runTransaction(async (transaction) => {
      const matchRef = db.collection(LEGACY_COLLECTIONS.MATCHES).doc(userID);
      const matchDoc = await transaction.get(matchRef);
      const matchData = matchDoc.exists ? matchDoc.data() : undefined;
      const acceptedUpdate = buildAcceptedMatchUpdate({
        userId: userID,
        matchedUserId,
        matches: matchData?.matches,
        waliRelation,
        notifyWali,
        timestamp,
        idempotencyKey,
      });

      transaction.set(matchRef, {
        matches: acceptedUpdate.matches,
        lastAcceptedMatchId: matchedUserId,
        matchAcceptanceUpdatedAt: timestamp,
        updatedAt: timestamp,
      }, { merge: true });

      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();
      transaction.set(auditRef, acceptedUpdate.auditEvent);

      if (acceptedUpdate.notificationOutboxEvent) {
        const notificationRef = db.collection(MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX_COLLECTION).doc();
        transaction.set(notificationRef, acceptedUpdate.notificationOutboxEvent);
      }

      return {
        status: "accepted",
        wali_notification_status: notifyWali ? "queued" : "not_requested",
        chat_id: null,
      };
    });
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error accepting match for ${userID}/${matchedUserId}:`, error);
    throw new HttpsError("internal", "Failed to accept match");
  }
});

export const declineMatch = onCall(async (request) => {
  const userID = requireAuthenticatedUid(request.auth);
  const { matchedUserId, reason, idempotencyKey } = parseDeclineMatchPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    return await db.runTransaction(async (transaction) => {
      const matchRef = db.collection(LEGACY_COLLECTIONS.MATCHES).doc(userID);
      const matchDoc = await transaction.get(matchRef);
      const matchData = matchDoc.exists ? matchDoc.data() : undefined;
      const declinedUpdate = buildDeclinedMatchUpdate({
        userId: userID,
        matchedUserId,
        matches: matchData?.matches,
        reason,
        timestamp,
        idempotencyKey,
      });

      transaction.set(matchRef, {
        matches: declinedUpdate.matches,
        lastDeclinedMatchId: matchedUserId,
        matchDeclinedAt: timestamp,
        updatedAt: timestamp,
      }, { merge: true });

      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();
      transaction.set(auditRef, declinedUpdate.auditEvent);

      return {
        status: "declined",
        matchedUserId,
      };
    });
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error declining match for ${userID}/${matchedUserId}:`, error);
    throw new HttpsError("internal", "Failed to decline match");
  }
});

export const unmatch = onCall(async (request) => {
  const userID = requireAuthenticatedUid(request.auth);
  const { matchedUserId, reason, idempotencyKey } = parseUnmatchPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    return await db.runTransaction(async (transaction) => {
      const matchRef = db.collection(LEGACY_COLLECTIONS.MATCHES).doc(userID);
      const matchedUserMatchRef = db.collection(LEGACY_COLLECTIONS.MATCHES).doc(matchedUserId);
      const matchDoc = await transaction.get(matchRef);
      const matchedUserMatchDoc = await transaction.get(matchedUserMatchRef);
      const matchData = matchDoc.exists ? matchDoc.data() : undefined;
      const matchedUserMatchData = matchedUserMatchDoc.exists ? matchedUserMatchDoc.data() : undefined;

      const unmatchedUpdate = buildUnmatchedMatchUpdate({
        userId: userID,
        matchedUserId,
        matches: matchData?.matches,
        reason,
        timestamp,
        idempotencyKey,
      });

      let reciprocalUnmatchedUpdate: ReturnType<typeof buildUnmatchedMatchUpdate> | undefined;
      if (Array.isArray(matchedUserMatchData?.matches)) {
        try {
          reciprocalUnmatchedUpdate = buildUnmatchedMatchUpdate({
            userId: matchedUserId,
            matchedUserId: userID,
            matches: matchedUserMatchData?.matches,
            timestamp,
            idempotencyKey,
          });
        } catch (reciprocalError) {
          if (!(reciprocalError instanceof HttpsError)) {
            throw reciprocalError;
          }
        }
      }

      transaction.set(matchRef, {
        matches: unmatchedUpdate.matches,
        lastUnmatchedUserId: matchedUserId,
        matchUnmatchedAt: timestamp,
        updatedAt: timestamp,
      }, { merge: true });

      if (reciprocalUnmatchedUpdate) {
        transaction.set(matchedUserMatchRef, {
          matches: reciprocalUnmatchedUpdate.matches,
          lastUnmatchedUserId: userID,
          matchUnmatchedAt: timestamp,
          updatedAt: timestamp,
        }, { merge: true });
      }

      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();
      transaction.set(auditRef, unmatchedUpdate.auditEvent);

      return {
        status: "unmatched",
        matchedUserId,
      };
    });
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error unmatching marriage user for ${userID}/${matchedUserId}:`, error);
    throw new HttpsError("internal", "Failed to unmatch marriage user");
  }
});
