import { getFirestore, FieldValue, DocumentSnapshot } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { z } from "zod";
import { LEGACY_COLLECTIONS } from "@livve-1/database-types";

import { verifiedContact } from "../users/contact";
import { requireAuthenticatedUid } from "./request-validation";
import { digest } from "./pair-evidence";
import { inactive } from "./profile-visibility";

const revision = z.string().regex(/^[0-9a-f]{64}$/);
const period = z.object({
  start: z.number().int().min(0).max(23), end: z.number().int().min(0).max(23),
  days: z.array(z.number().int().min(0).max(6)).min(1).max(7),
}).strict().refine(value => value.start !== value.end && new Set(value.days).size === value.days.length);
const schedule = z.array(period).max(7);
const device = z.string().min(1).max(4096).regex(/^[!-~]+$/);
const change = z.discriminatedUnion("enabled", [
  z.object({ enabled: z.literal(false), revision }).strict(),
  z.object({ enabled: z.literal(true), revision, hours: schedule,
    fcmToken: device, platform: z.enum(["web", "ios", "android"]) }).strict(),
]);

function version(settings: DocumentSnapshot) {
  const time = settings.updateTime!;
  return digest(JSON.stringify([settings.id, time.seconds, time.nanoseconds]));
}

function sandbox() {
  if (process.env.JM_IDENTITY_ENVIRONMENT !== "sandbox") {
    throw new HttpsError("failed-precondition", "Review alerts unavailable.");
  }
}

export function withinHours(raw: unknown, now: Date) {
  if (raw === undefined) return true; // Existing registrations have no schedule.
  const parsed = schedule.safeParse(raw);
  if (!parsed.success) return false;
  if (!parsed.data.length) return true;
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/Stockholm", weekday: "short", hour: "2-digit", hourCycle: "h23",
  }).formatToParts(now);
  const day = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(
    parts.find(p => p.type === "weekday")!.value);
  const hour = Number(parts.find(p => p.type === "hour")!.value);
  return parsed.data.some(({ start, end, days }) => start < end
    ? days.includes(day) && start <= hour && hour < end
    : (days.includes(day) && hour >= start) || (days.includes((day + 6) % 7) && hour < end));
}

export function reviewDevice(settings: FirebaseFirestore.DocumentData | undefined, uid: string) {
  const n = settings?.notification;
  const token = device.safeParse(n?.fcmToken);
  if (!token.success || settings?.userId !== uid || n?.enabled !== true ||
      n.preferences?.enabled !== true || (n.preferences.matchAccepted !== undefined &&
      n.preferences.matchAccepted !== true)) return undefined;
  return token.data;
}

function settingsFor(uid: string) {
  return getFirestore().collection(LEGACY_COLLECTIONS.USER_SETTINGS).doc(uid);
}

export const getReviewAlerts = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  sandbox();
  if (!z.object({}).strict().safeParse(request.data).success) {
    throw new HttpsError("invalid-argument", "No account argument allowed.");
  }
  const db = getFirestore();
  const [settings, profile] = await db.getAll(settingsFor(uid), db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(uid));
  if (settings.get("userId") !== uid || profile.get("userId") !== uid || profile.get("userMetadata.isDeleted") === true) {
    throw new HttpsError("failed-precondition", "Settings unavailable.");
  }
  const n = settings.get("notification");
  const hours = schedule.safeParse(n?.reviewHours === undefined ? [] : n.reviewHours);
  return {
    enabled: !!reviewDevice(settings.data(), uid),
    revision: version(settings), hours: hours.success ? hours.data : null,
    verified: verifiedContact(request.auth?.token),
  };
});

export const setReviewAlerts = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  sandbox();
  const parsed = change.safeParse(request.data);
  if (!parsed.success) throw new HttpsError("invalid-argument", "Invalid review preferences.");
  const input = parsed.data;
  const db = getFirestore();
  const ref = settingsFor(uid);
  await db.runTransaction(async tx => {
    const [settings, profile] = await tx.getAll(ref, db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(uid));
    if (settings.get("userId") !== uid || profile.get("userId") !== uid) {
      throw new HttpsError("failed-precondition", "Account unavailable.");
    }
    if (input.revision !== version(settings)) throw new HttpsError("aborted", "Reload preferences.");
    if (input.enabled) {
      if (!verifiedContact(request.auth?.token) || inactive(profile)) {
        throw new HttpsError("permission-denied", "Verified contact required.");
      }
      const owners = await tx.get(ref.parent.where("notification.fcmToken", "==", input.fcmToken).limit(2));
      if (owners.docs.some(doc => doc.id !== uid)) {
        throw new HttpsError("failed-precondition", "Device unavailable.");
      }
    }
    const now = FieldValue.serverTimestamp();
    tx.update(ref, {
      "notification.enabled": input.enabled,
      "notification.preferences.enabled": input.enabled,
      "notification.preferences.matchAccepted": input.enabled,
      "notification.fcmToken": input.enabled ? input.fcmToken : FieldValue.delete(),
      "notification.fcmTokenUpdatedAt": now,
      "notification.platform": input.enabled ? input.platform : FieldValue.delete(),
      "notification.reviewHours": input.enabled ? input.hours : FieldValue.delete(),
      updatedAt: now,
    });
    tx.create(db.collection(LEGACY_COLLECTIONS.AUDIT_LOGS).doc(), {
      type: "review_alerts_changed", actorUserId: uid, enabled: input.enabled, createdAt: now,
    });
  });
  return { enabled: input.enabled };
});
