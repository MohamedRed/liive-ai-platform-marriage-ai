import { HttpsError, onCall } from "firebase-functions/v2/https";
import * as functions from 'firebase-functions/v1';
import { logger } from "firebase-functions";
import * as admin from 'firebase-admin';
import { firestore } from "firebase-admin";
import { UserRecord } from "firebase-admin/auth";
import { initializeRegistration, profileChanges } from "./registration";
import { notificationChanges } from "./notification-preferences";
import { closeDeletedAccount } from "./deletion";

export { initializePhoneAccount } from "./contact";
export { recordReferral } from "./referrals";
export { getNetworkParticipation, setNetworkParticipation } from "./participation";
export { getPartnerPreferences, setPartnerPreferences } from "./partner-preferences";

import { 
  UserInfo,
  UserSettings,
  LEGACY_COLLECTIONS
} from '@livve-1/database-types';

/**
 * Get user profile information
 */
export async function getUserProfile(userID: string): Promise<UserInfo> {
  try {
    // Using legacy collections until migration to separate databases is complete
    const db = admin.firestore();
    const userDoc = await db
      .collection(LEGACY_COLLECTIONS.USER_INFO)
      .doc(userID)
      .get();

    if (!userDoc.exists) {
      throw new Error(`User profile not found for ID: ${userID}`);
    }

    return userDoc.data() as UserInfo;
  } catch {
    logger.error("Could not retrieve the account profile");
    throw new Error("Failed to retrieve user profile");
  }
}

/**
 * Get user notification settings
 */
export async function getUserSettings(userID: string): Promise<UserSettings | null> {
  try {
    // Using legacy collections until migration to separate databases is complete
    const db = admin.firestore();
    const settingsDoc = await db
      .collection(LEGACY_COLLECTIONS.USER_SETTINGS)
      .doc(userID)
      .get();

    if (!settingsDoc.exists) {
      return null;
    }

    return settingsDoc.data() as UserSettings;
  } catch {
    logger.error("Could not retrieve account settings");
    return null;
  }
}

/**
 * Update user profile information
 */
export const updateUserProfile = onCall(async (request) => {
  if (!request.auth) throw new HttpsError("unauthenticated", "Sign in to edit your profile.");
  const changes = profileChanges(request.data);
  const user = await admin.auth().getUser(request.auth.uid);
  if (user.disabled) throw new HttpsError("permission-denied", "Account unavailable.");
  await initializeRegistration(admin.firestore(), user, changes);
  return { success: true };
});

/**
 * Update user notification settings
 */
export const updateUserSettings = onCall(async (request) => {
  if (!request.auth?.uid || request.auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to change notification preferences.");
  }

  const userID = request.auth.uid;
  const timestamp = firestore.Timestamp.now();

  try {
    // Using legacy collections until migration to separate databases is complete
    const db = admin.firestore();
    
    await db.runTransaction(async tx => {
      const ref = db.collection(LEGACY_COLLECTIONS.USER_SETTINGS).doc(userID);
      const [profile, settings] = await tx.getAll(db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(userID), ref);
      if (profile.get("userId") !== userID || profile.get("userMetadata.isDeleted") === true ||
          settings.get("userId") !== userID) {
        throw new HttpsError("failed-precondition", "Account unavailable.");
      }
      tx.set(ref, { ...notificationChanges(request.data), updatedAt: timestamp }, { merge: true });
    });
    return { success: true };
  } catch (error) {
    if (error instanceof HttpsError) throw error;
    logger.error("Could not update account settings");
    throw new Error("Failed to update user settings");
  }
});

/**
 * Creates initial documents for a newly created user.
 * Triggered when a new Firebase Authentication user is created.
 */
export const createUserDocuments = functions.auth.user().onCreate(async (user: UserRecord) => {
  await initializeRegistration(admin.firestore(), user);
});

// Firebase Auth handles recent sign-in and the user's explicit delete action.
// Check the server environment before the web client requests deletion.
export const checkAccountRemoval = onCall(async ({ auth, data }) => {
  if (!auth?.uid || auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to continue.");
  }
  if (process.env.JM_IDENTITY_ENVIRONMENT !== "sandbox" || !auth.token.aud ||
      !data || typeof data !== "object" || Array.isArray(data) || Object.keys(data).length) {
    throw new HttpsError("failed-precondition", "Account removal unavailable.");
  }
  return { projectId: auth.token.aud };
});

export const deleteRegistrationReceipt = functions.runWith({ failurePolicy: true }).auth.user()
  .onDelete(async (user: UserRecord) => {
    await closeDeletedAccount(admin.firestore(), user.uid);
  });

/**
 * Log an audit event
 */
export async function logAuditEvent(
  userID: string,
  action: string,
  domain: string,
  source: 'user' | 'system' | 'admin'
): Promise<void> {
  try {
    // Using legacy collections until migration to separate databases is complete
    const db = admin.firestore();
    
    await db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).add({
      userId: userID,
      action,
      domain,
      source,
      timestamp: firestore.Timestamp.now()
    });
  } catch {
    logger.error("Could not write the account audit event");
  }
}
