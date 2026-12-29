import { withinHours } from "./review-alerts";
import { claimNotification, reviewPending } from "./review-notification";
import { logger } from "firebase-functions";
import * as admin from "firebase-admin";
import { firestore } from "firebase-admin";
import { LEGACY_COLLECTIONS } from "@livve-1/database-types";

import { MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX_COLLECTION } from "./match-acceptance";

export const MATCH_NOTIFICATION_MAX_ATTEMPTS = 5;
const MATCH_NOTIFICATION_BATCH_SIZE = 25;

type MatchNotificationDeliveryResult = "sent" | "failed" | "dead_letter" | "skipped";

interface MatchAcceptanceNotificationEvent {
  type?: unknown;
  status?: unknown;
  attempts?: unknown;
  userId?: unknown;
  matchedUserId?: unknown;
  waliId?: unknown;
  revision?: unknown;
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function errorCode(error: unknown): string | undefined {
  if (!error || typeof error !== "object") {
    return undefined;
  }
  const code = (error as { code?: unknown }).code;
  return typeof code === "string" ? code : undefined;
}

function isPermanentFcmTokenError(error: unknown): boolean {
  return [
    "messaging/registration-token-not-registered",
    "messaging/invalid-registration-token",
  ].includes(errorCode(error) ?? "");
}

function stringField(value: unknown): string | undefined {
  if (typeof value !== "string") {
    return undefined;
  }
  const trimmed = value.trim();
  return trimmed || undefined;
}

type Delivery = { ref: firestore.DocumentReference; lease: firestore.Timestamp };

async function finish(delivery: Delivery, data: firestore.UpdateData<firestore.DocumentData>) {
  await delivery.ref.update({
    ...data, updatedAt: firestore.FieldValue.serverTimestamp(), leaseUntil: firestore.FieldValue.delete(),
  }, { lastUpdateTime: delivery.lease });
}

async function markNotificationSkipped(delivery: Delivery, reason: string) {
  await finish(delivery, {
    status: "skipped", lastError: reason, skippedAt: firestore.FieldValue.serverTimestamp(),
  });
}

async function markNotificationDeadLetter(delivery: Delivery, reason: string) {
  await finish(delivery, {
    status: "dead_letter", lastError: reason, deadLetteredAt: firestore.FieldValue.serverTimestamp(),
  });
}

async function clearInvalidWaliFcmToken(settings: firestore.DocumentSnapshot, reason: string) {
  try {
    await settings.ref.update({
      "notification.fcmToken": firestore.FieldValue.delete(),
      "notification.fcmTokenInvalidatedAt": firestore.FieldValue.serverTimestamp(),
      "notification.fcmTokenInvalidationReason": reason,
      updatedAt: firestore.FieldValue.serverTimestamp(),
    }, { lastUpdateTime: settings.updateTime });
  } catch (error) {
    // The account might already have registered a different device.
    if (![5, 9].includes((error as { code: number }).code)) throw error;
  }
}

function getWaliFcmToken(settings: firestore.DocumentData | undefined, waliId: string): string | undefined {
  const notification = settings?.notification;
  const preferences = notification?.preferences;
  if (settings?.userId !== waliId || notification?.enabled !== true || preferences?.enabled !== true ||
      !withinHours(notification.reviewHours, new Date()) ||
      (preferences.matchAccepted !== undefined && preferences.matchAccepted !== true)) return undefined;
  return stringField(notification.fcmToken);
}

function parseNotificationEvent(data: MatchAcceptanceNotificationEvent): {
  attempts: number;
  userId: string;
  matchedUserId: string;
  waliId: string;
  revision: string;
} {
  const userId = stringField(data.userId);
  const matchedUserId = stringField(data.matchedUserId);
  const waliId = stringField(data.waliId);

  if (data.type !== "wali_match_acceptance_requested" || !userId || !matchedUserId || !waliId) {
    throw new Error("Invalid match acceptance notification outbox payload");
  }

  return {
    revision: stringField(data.revision) ?? "",
    attempts: typeof data.attempts === "number" ? data.attempts : 0,
    userId,
    matchedUserId,
    waliId,
  };
}

export async function deliverMatchAcceptanceNotification(
  db: firestore.Firestore,
  messaging: admin.messaging.Messaging,
  doc: firestore.QueryDocumentSnapshot,
): Promise<MatchNotificationDeliveryResult> {
  const lease = await claimNotification(doc);
  if (!lease) return "skipped";
  const delivery = { ref: doc.ref, lease };
  let event: ReturnType<typeof parseNotificationEvent>;
  try {
    event = parseNotificationEvent(doc.data() as MatchAcceptanceNotificationEvent);
  } catch (error) {
    await markNotificationDeadLetter(delivery, errorMessage(error));
    return "dead_letter";
  }

  if (event.attempts >= MATCH_NOTIFICATION_MAX_ATTEMPTS) {
    await markNotificationDeadLetter(delivery, "Maximum match notification delivery attempts exceeded");
    return "dead_letter";
  }

  const settingsDoc = await db.collection(LEGACY_COLLECTIONS.USER_SETTINGS).doc(event.waliId).get();
  const fcmToken = settingsDoc.exists ? getWaliFcmToken(settingsDoc.data(), event.waliId) : undefined;

  if (!fcmToken) {
    await markNotificationSkipped(delivery, "Notification device unavailable");
    return "skipped";
  }

  if (!event.revision || !await reviewPending(db, doc.ref, lease, event, settingsDoc)) {
    await markNotificationSkipped(delivery, "Review unavailable");
    return "skipped";
  }
  let fcmMessageId: string;
  try {
    fcmMessageId = await messaging.send({
      token: fcmToken,
      notification: { title: "Just Married", body: "Open the app to review an update." },
      data: { type: "account_update" },
    });
  } catch (error) {
    logger.error("Review notification failed");
    if (isPermanentFcmTokenError(error)) {
      await clearInvalidWaliFcmToken(settingsDoc, errorCode(error) ?? errorMessage(error));
      await markNotificationSkipped(delivery, "Wali FCM token is permanently invalid");
      return "skipped";
    }
    await finish(delivery, {
      status: "delivery_failed", attempts: firestore.FieldValue.increment(1), lastError: "Delivery failed",
    });
    return "failed";
  }
  await finish(delivery, { status: "sent", fcmMessageId, sentAt: firestore.FieldValue.serverTimestamp() });
  return "sent";
}

export async function processPendingMatchAcceptanceNotificationsHandler(): Promise<void> {
  const db = admin.firestore();
  const messaging = admin.messaging();
  const snapshot = await db
    .collection(MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX_COLLECTION)
    .where("status", "in", ["pending", "delivery_failed"])
    .orderBy("createdAt", "asc")
    .limit(MATCH_NOTIFICATION_BATCH_SIZE)
    .get();

  const counts: Record<MatchNotificationDeliveryResult, number> = {
    sent: 0,
    failed: 0,
    dead_letter: 0,
    skipped: 0,
  };

  for (const doc of snapshot.docs) {
    const result = await deliverMatchAcceptanceNotification(db, messaging, doc);
    counts[result] += 1;
  }

  logger.info("Processed pending Marriage AI match acceptance notifications", {
    scanned: snapshot.size,
    ...counts,
  });
}
