import { HttpsError, onCall } from "firebase-functions/v2/https";
import * as functions from 'firebase-functions/v1';
import { logger } from "firebase-functions";
import * as admin from 'firebase-admin';
import { firestore } from "firebase-admin";
import { UserRecord } from "firebase-admin/auth";
import { initializeRegistration, profileChanges } from "./registration";
import { receiptFor } from "./referrals";

export { initializePhoneAccount } from "./contact";
export { recordReferral } from "./referrals";
export { setNetworkParticipation } from "./participation";
export { setPartnerPreferences } from "./partner-preferences";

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
  } catch (error) {
    console.error(`Error retrieving user profile for ${userID}:`, error);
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
  } catch (error) {
    console.error(`Error retrieving user settings for ${userID}:`, error);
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
  if (!request.auth) {
    throw new Error("Unauthorized. You must be logged in to update your settings.");
  }

  const userID = request.auth.uid;
  const settings = request.data;
  const timestamp = firestore.Timestamp.now();

  try {
    // Using legacy collections until migration to separate databases is complete
    const db = admin.firestore();
    
    // Validate settings here...
    
    await db
      .collection(LEGACY_COLLECTIONS.USER_SETTINGS)
      .doc(userID)
      .set({
        ...settings,
        updatedAt: timestamp
      }, { merge: true });

    logger.info(`User settings updated for ${userID}`);
    return { success: true };
  } catch (error) {
    logger.error(`Error updating user settings for ${userID}:`, error);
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

export const deleteRegistrationReceipt = functions.auth.user().onDelete(async (user: UserRecord) => {
  await receiptFor(admin.firestore(), user.uid).delete();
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
    
    logger.info(`Audit log created for user ${userID}, action: ${action}`);
  } catch (error) {
    logger.error(`Error creating audit log for ${userID}:`, error);
  }
} 