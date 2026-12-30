import { HttpsError, onCall } from "firebase-functions/v2/https";
import { logger } from "firebase-functions";
import * as admin from 'firebase-admin';
import { firestore } from "firebase-admin";
import { LEGACY_COLLECTIONS } from '@livve-1/database-types';
import { requireAuthenticatedUid } from "./request-validation";
import { digest } from "./pair-evidence";
import { requestRefresh } from "../users/refresh";
import {
  buildMarriageSafetyBlockWrite, buildMarriageSafetyEscalationResolutionWrite, buildMarriageSafetyReportReviewWrite,
  buildMarriageSafetyReportWrite, buildMarriageSafetyWarningAcknowledgementWrite,
  parseAcknowledgeMarriageWarningPayload, parseBlockMarriageUserPayload, parseReportMarriageUserPayload,
  parseResolveMarriageEscalationPayload, parseReviewMarriageReportPayload, requireMarriageSafetyModerator,
  USER_SAFETY_BLOCKS_COLLECTION, USER_SAFETY_ESCALATIONS_COLLECTION, USER_SAFETY_REPORTS_COLLECTION,
  USER_SAFETY_WARNINGS_COLLECTION,
} from "./safety";

function requireAccount(snapshot: firestore.DocumentSnapshot, uid: string) {
  if (snapshot.get("userId") !== uid || snapshot.get("userMetadata.isDeleted") === true) {
    throw new HttpsError("failed-precondition", "Account unavailable.");
  }
}

function block(report: boolean) {
  return onCall(async request => {
    const actorUserId = requireAuthenticatedUid(request.auth);
    const payload = parseBlockMarriageUserPayload(request.data);
    const { targetUserId } = payload;
    const timestamp = firestore.Timestamp.now();
    const db = admin.firestore();
    const blockWrite = buildMarriageSafetyBlockWrite({ actorUserId, payload, timestamp });
    const blockRef = db.collection(USER_SAFETY_BLOCKS_COLLECTION).doc(blockWrite.blockId);
    const reportRef = db.collection(USER_SAFETY_REPORTS_COLLECTION).doc("block_" + blockWrite.blockId);
    const exclusionRef = db.collection("MATCH_EXCLUSIONS").doc(actorUserId);
    const audit = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS);

    try {
      await db.runTransaction(async transaction => {
        const [account, previous, exclusions] = await transaction.getAll(
          db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(actorUserId), blockRef, exclusionRef,
        );
        requireAccount(account, actorUserId);
        const reported = report && (await transaction.get(reportRef)).exists;
        const excluded = exclusions.get("excluded");
        if (exclusions.exists && !Array.isArray(excluded)) {
          throw new HttpsError("failed-precondition", "Account unavailable.");
        }
        if (!excluded?.includes(targetUserId)) {
          transaction.set(exclusionRef, { excluded: firestore.FieldValue.arrayUnion(targetUserId) }, { merge: true });
          if (account.get("matching.enabled") === true) requestRefresh(transaction, db, actorUserId, timestamp);
        }
        if (!previous.exists) {
          transaction.create(blockRef, blockWrite.blockRecord);
          transaction.create(audit.doc(), blockWrite.auditEvent);
        }
        if (report && !reported) {
          const write = buildMarriageSafetyReportWrite({
            actorUserId, payload: { targetUserId, category: "safety_concern" }, timestamp,
          });
          transaction.create(reportRef, write.reportRecord);
          transaction.create(audit.doc(), { ...write.auditEvent, reportId: reportRef.id });
        }
      });
      return { status: report ? "blocked_and_reported" : "blocked", targetUserId };
    } catch (error) {
      if (error instanceof HttpsError) throw error;
      logger.error("Block request failed");
      throw new HttpsError("internal", "Failed to block marriage user");
    }
  });
}

export const blockMarriageUser = block(false);
export const blockAndReportMarriageUser = block(true);

export const reportMarriageUser = onCall(async request => {
  const actorUserId = requireAuthenticatedUid(request.auth);
  const payload = parseReportMarriageUserPayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();
  const reportWrite = buildMarriageSafetyReportWrite({ actorUserId, payload, timestamp });
  const reports = db.collection(USER_SAFETY_REPORTS_COLLECTION);
  const reportRef = payload.idempotencyKey
    ? reports.doc(digest(JSON.stringify([actorUserId, payload.idempotencyKey]))) : reports.doc();

  try {
    await db.runTransaction(async transaction => {
      const [account, previous] = await transaction.getAll(
        db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(actorUserId), reportRef,
      );
      requireAccount(account, actorUserId);
      if (previous.exists) {
        if (["reporterUserId", "targetUserId", "category", "description"].some(
          field => previous.get(field) !== reportWrite.reportRecord[field])) {
          throw new HttpsError("already-exists", "Report request already used.");
        }
        return;
      }
      transaction.create(reportRef, reportWrite.reportRecord);
      transaction.create(db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc(), {
        ...reportWrite.auditEvent, reportId: reportRef.id,
      });
    });
    return { status: "reported", targetUserId: payload.targetUserId };
  } catch (error) {
    if (error instanceof HttpsError) throw error;
    logger.error("Safety report submission failed");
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

      if (reportReviewWrite.targetUserId && reportReviewWrite.targetUserUpdate) {
        const targetUserRef = db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(reportReviewWrite.targetUserId);
        requireAccount(await transaction.get(targetUserRef), reportReviewWrite.targetUserId);
        transaction.set(targetUserRef, reportReviewWrite.targetUserUpdate, { merge: true });
      }
      transaction.set(reportRef, reportReviewWrite.reportUpdate, { merge: true });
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
    logger.error("Safety report review failed");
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
    logger.error("Safety escalation resolution failed");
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
    logger.error("Safety warning acknowledgment failed");
    throw new HttpsError("internal", "Failed to acknowledge marriage safety warning");
  }
});
