import { isDeepStrictEqual } from "node:util";
import { Firestore, getFirestore, Timestamp, Transaction } from "firebase-admin/firestore";
import { CallableRequest, HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS } from "@livve-1/database-types";
import { z } from "zod";
import { requestRefresh } from "./refresh";

const city = z.enum(["uppsala", "stockholm"]);
const years = z.number().int().min(18).max(119);
const change = z.object({
  requestId: z.string().uuid(),
  expectedRevision: z.string().uuid().nullable(),
  ageRange: z.object({ min: years, max: years }).strict().refine(age => age.min <= age.max),
  geography: z.object({
    home: city,
    maxDistanceKm: z.number().int().min(0).max(1000),
    relocateTo: z.array(city).max(1),
    acceptIncoming: z.boolean(),
  }).strict().refine(geo => !geo.relocateTo.includes(geo.home)),
}).strict();

export function parsePreferences(input: unknown) {
  const parsed = change.safeParse(input);
  if (!parsed.success) throw new HttpsError("invalid-argument", "Invalid matching preferences.");
  return parsed.data;
}

function owner(auth: CallableRequest["auth"]) {
  if (!auth?.uid || auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to manage preferences.");
  }
  return auth.uid;
}

async function readOwner(tx: Transaction, db: Firestore, uid: string) {
  const profile = db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(uid);
  const [current, wali] = await tx.getAll(profile, db.collection(LEGACY_COLLECTIONS.WALI_INFO).doc(uid));
  if (wali.exists || current.get("userId") !== uid || current.get("userMetadata.isDeleted") === true) {
    throw new HttpsError("failed-precondition", "Profile unavailable.");
  }
  return current;
}

const savedPreferences = z.object({
  revision: change.shape.requestId, ageRange: change.shape.ageRange, geography: change.shape.geography,
});

export const getPartnerPreferences = onCall(async ({ auth, data }) => {
  const uid = owner(auth);
  if (!z.object({}).strict().safeParse(data).success) {
    throw new HttpsError("invalid-argument", "No account selector is allowed.");
  }
  const db = getFirestore();
  return db.runTransaction(async tx => {
    const saved = (await readOwner(tx, db, uid)).get("preferences");
    if (saved?.revision == null) return { preferences: null };
    const parsed = savedPreferences.safeParse(saved);
    if (!parsed.success) throw new HttpsError("failed-precondition", "Invalid saved preferences.");
    return { preferences: parsed.data };
  }, { readOnly: true });
});

export async function savePreferences(db: Firestore, uid: string, input: unknown) {
  const { requestId, expectedRevision, ageRange, geography } = parsePreferences(input);
  await db.runTransaction(async tx => {
    const current = await readOwner(tx, db, uid);
    const previous = current.get("preferences");
    const revision = previous?.revision ?? null;
    if (revision === requestId && isDeepStrictEqual(previous.ageRange, ageRange) &&
        isDeepStrictEqual(previous.geography, geography)) return;
    if (revision !== expectedRevision || revision === requestId) {
      throw new HttpsError("aborted", "Preferences changed. Review the current settings.");
    }
    const now = Timestamp.now();
    tx.update(current.ref, {
      "preferences.ageRange": ageRange, "preferences.geography": geography,
      "preferences.revision": requestId, updatedAt: now,
    });
    if (current.get("matching.enabled") === true) requestRefresh(tx, db, uid, now);
  });
  return { revision: requestId };
}

export const setPartnerPreferences = onCall(async ({ auth, data }) => {
  const uid = owner(auth);
  return savePreferences(getFirestore(), uid, data);
});
