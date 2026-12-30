import { HttpsError, onCall } from "firebase-functions/v2/https";
import { logger } from "firebase-functions";
import * as admin from 'firebase-admin';
import { firestore } from "firebase-admin";
import { LEGACY_COLLECTIONS } from '@livve-1/database-types';
import { buildNotificationDeviceRegistrationWrite, parseRegisterNotificationDevicePayload } from "./notification-settings";
import { inactive } from "./profile-visibility";
import { verifiedContact } from "../users/contact";
import { requireAuthenticatedUid } from "./request-validation";

export const registerNotificationDevice = onCall(async (request) => {
  const userID = requireAuthenticatedUid(request.auth);
  const payload = parseRegisterNotificationDevicePayload(request.data);
  const timestamp = firestore.Timestamp.now();
  const db = admin.firestore();

  try {
    await db.runTransaction(async (transaction) => {
      const settingsRef = db.collection(LEGACY_COLLECTIONS.USER_SETTINGS).doc(userID);
      const [settingsDoc, profile] = await transaction.getAll(
        settingsRef, db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(userID),
      );
      if (profile.get("userId") !== userID || inactive(profile) ||
          settingsDoc.get("userId") !== userID) {
        throw new HttpsError("failed-precondition", "Account unavailable.");
      }
      if (!verifiedContact(request.auth?.token)) {
        throw new HttpsError("permission-denied", "Verify your sign-in method first.");
      }
      const owners = await transaction.get(settingsRef.parent.where("notification.fcmToken", "==", payload.fcmToken).limit(2));
      if (owners.docs.some(doc => doc.id !== userID)) {
        throw new HttpsError("failed-precondition", "Device unavailable.");
      }
      const notificationWrite = buildNotificationDeviceRegistrationWrite({
        userId: userID,
        payload,
        existingSettings: settingsDoc.data(),
        timestamp,
      });
      const auditRef = db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc();

      transaction.set(settingsRef, notificationWrite.settingsRecord, { merge: true });
      transaction.set(auditRef, notificationWrite.auditEvent);
    });

    return {
      status: "registered",
      platform: payload.platform ?? null,
    };
  } catch (error) {
    if (error instanceof HttpsError) {
      throw error;
    }
    logger.error("Notification device registration failed");
    throw new HttpsError("internal", "Failed to register notification device");
  }
});
