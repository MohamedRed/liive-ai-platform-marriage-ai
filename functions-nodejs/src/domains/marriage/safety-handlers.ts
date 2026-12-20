import { HttpsError, onCall } from "firebase-functions/v2/https";
import { logger } from "firebase-functions";
import * as admin from 'firebase-admin';
import { firestore } from "firebase-admin";
import { LEGACY_COLLECTIONS } from '@livve-1/database-types';
import { requireAuthenticatedUid } from "./request-validation";
import { buildMarriageSafetyBlockWrite, buildMarriageSafetyEscalationResolutionWrite, buildMarriageSafetyReportReviewWrite, buildMarriageSafetyReportWrite, buildMarriageSafetyWarningAcknowledgementWrite, parseAcknowledgeMarriageWarningPayload, parseBlockMarriageUserPayload, parseReportMarriageUserPayload, parseResolveMarriageEscalationPayload, parseReviewMarriageReportPayload, requireMarriageSafetyModerator, USER_SAFETY_BLOCKS_COLLECTION, USER_SAFETY_ESCALATIONS_COLLECTION, USER_SAFETY_REPORTS_COLLECTION, USER_SAFETY_WARNINGS_COLLECTION } from "./safety";

export const blockMarriageUser = onCall(async (request) => {
  const actorUserId = requireAuthenticatedUid(request.auth);
  const payload = parseBlockMarriageUserPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    await db.runTransaction(async (transaction) => {
      const blockWrite = buildMarriageSafetyBlockWrite({
        actorUserId,
        payload,
        timestamp,
      });
      const userRef = db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(actorUserId);
      const blockRef = db.collection(USER_SAFETY_BLOCKS_COLLECTION).doc(blockWrite.blockId);
      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();

      transaction.set(userRef, {
        blockedUserIds: firestore.FieldValue.arrayUnion(payload.targetUserId),
        safety: {
          blockedUserIds: firestore.FieldValue.arrayUnion(payload.targetUserId),
          updatedAt: timestamp,
        },
        updatedAt: timestamp,
      }, { merge: true });
      transaction.set(blockRef, blockWrite.blockRecord, { merge: true });
      transaction.set(auditRef, blockWrite.auditEvent);
    });

    return {
      status: "blocked",
      targetUserId: payload.targetUserId,
    };
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error blocking marriage user for ${actorUserId}/${payload.targetUserId}:`, error);
    throw new HttpsError("internal", "Failed to block marriage user");
  }
});

export const reportMarriageUser = onCall(async (request) => {
  const actorUserId = requireAuthenticatedUid(request.auth);
  const payload = parseReportMarriageUserPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    await db.runTransaction(async (transaction) => {
      const reportWrite = buildMarriageSafetyReportWrite({
        actorUserId,
        payload,
        timestamp,
      });
      const reportRef = db.collection(USER_SAFETY_REPORTS_COLLECTION).doc();
      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();

      transaction.set(reportRef, reportWrite.reportRecord);
      transaction.set(auditRef, {
        ...reportWrite.auditEvent,
        reportId: reportRef.id,
      });
    });

    return {
      status: "reported",
      targetUserId: payload.targetUserId,
    };
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error reporting marriage user for ${actorUserId}/${payload.targetUserId}:`, error);
    throw new HttpsError("internal", "Failed to report marriage user");
  }
});

export const reviewMarriageReport = onCall(async (request) => {
  const moderatorUserId = requireMarriageSafetyModerator(request.auth);
  const payload = parseReviewMarriageReportPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    return await db.runTransaction(async (transaction) => {
      const reportRef = db.collection(USER_SAFETY_REPORTS_COLLECTION).doc(payload.reportId);
      const reportDoc = await transaction.get(reportRef);
      if (!reportDoc.exists) {
        throw new HttpsError("not-found", "Marriage safety report is not available for review.");
      }

      const reportReviewWrite = buildMarriageSafetyReportReviewWrite({
        moderatorUserId,
        payload,
        existingReport: reportDoc.data() ?? {},
        timestamp,
      });
      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();

      transaction.set(reportRef, reportReviewWrite.reportUpdate, { merge: true });
      if (reportReviewWrite.targetUserId && reportReviewWrite.targetUserUpdate) {
        const targetUserRef = db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(reportReviewWrite.targetUserId);
        transaction.set(targetUserRef, reportReviewWrite.targetUserUpdate, { merge: true });
      }
      if (reportReviewWrite.escalationRecord) {
        const escalationRef = db.collection(USER_SAFETY_ESCALATIONS_COLLECTION).doc();
        transaction.set(escalationRef, reportReviewWrite.escalationRecord);
      }
      if (reportReviewWrite.warningRecord) {
        const warningRef = db.collection(USER_SAFETY_WARNINGS_COLLECTION).doc();
        transaction.set(warningRef, reportReviewWrite.warningRecord);
      }
      transaction.set(auditRef, reportReviewWrite.auditEvent);

      return {
        status: payload.status,
        reportId: payload.reportId,
      };
    });
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error reviewing marriage safety report ${payload.reportId} by ${moderatorUserId}:`, error);
    throw new HttpsError("internal", "Failed to review marriage safety report");
  }
});

export const resolveMarriageSafetyEscalation = onCall(async (request) => {
  const moderatorUserId = requireMarriageSafetyModerator(request.auth);
  const payload = parseResolveMarriageEscalationPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    return await db.runTransaction(async (transaction) => {
      const escalationRef = db.collection(USER_SAFETY_ESCALATIONS_COLLECTION).doc(payload.escalationId);
      const escalationDoc = await transaction.get(escalationRef);
      if (!escalationDoc.exists) {
        throw new HttpsError("not-found", "Marriage safety escalation is not available for resolution.");
      }

      const escalationResolutionWrite = buildMarriageSafetyEscalationResolutionWrite({
        moderatorUserId,
        payload,
        existingEscalation: escalationDoc.data() ?? {},
        timestamp,
      });
      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();

      transaction.set(escalationRef, escalationResolutionWrite.escalationUpdate, { merge: true });
      transaction.set(auditRef, escalationResolutionWrite.auditEvent);

      return {
        status: payload.status,
        escalationId: payload.escalationId,
      };
    });
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error resolving marriage safety escalation ${payload.escalationId} by ${moderatorUserId}:`, error);
    throw new HttpsError("internal", "Failed to resolve marriage safety escalation");
  }
});

export const acknowledgeMarriageSafetyWarning = onCall(async (request) => {
  const actorUserId = requireAuthenticatedUid(request.auth);
  const payload = parseAcknowledgeMarriageWarningPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    return await db.runTransaction(async (transaction) => {
      const warningRef = db.collection(USER_SAFETY_WARNINGS_COLLECTION).doc(payload.warningId);
      const warningDoc = await transaction.get(warningRef);
      if (!warningDoc.exists) {
        throw new HttpsError("not-found", "Marriage safety warning is not available for acknowledgement.");
      }

      const warningAcknowledgementWrite = buildMarriageSafetyWarningAcknowledgementWrite({
        actorUserId,
        payload,
        existingWarning: warningDoc.data() ?? {},
        timestamp,
      });
      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();

      transaction.set(warningRef, warningAcknowledgementWrite.warningUpdate, { merge: true });
      transaction.set(auditRef, warningAcknowledgementWrite.auditEvent);

      return {
        status: "acknowledged",
        warningId: payload.warningId,
      };
    });
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error(`Error acknowledging marriage safety warning ${payload.warningId} by ${actorUserId}:`, error);
    throw new HttpsError("internal", "Failed to acknowledge marriage safety warning");
  }
});
