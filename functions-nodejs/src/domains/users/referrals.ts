import { createHash, randomBytes } from "node:crypto";
import { getAuth } from "firebase-admin/auth";
import { FieldValue, Firestore, getFirestore, Timestamp } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { z } from "zod";

const CAMPAIGNS = "REGISTRATION_CAMPAIGNS";
const RECEIPTS = "REGISTRATION_RECEIPTS";
const SIGNUP_WINDOW_MS = 15 * 60 * 1000;
const digest = (value: string) => createHash("sha256").update(value).digest("hex");

export const channel = z.enum([
  "student-association", "marriage-group", "matchmaker", "imam",
  "mosque", "creator", "personal", "social",
]);

const attribution = z.object({
  code: z.string().regex(/^[a-f0-9]{48}$/),
  consent: z.literal(true),
}).strict();

export function parseAttribution(data: unknown) {
  const result = attribution.safeParse(data);
  if (!result.success) throw new HttpsError("invalid-argument", "Invalid referral consent.");
  return result.data;
}

// Only the administrative CLI can issue campaigns. The raw token is returned once.
export async function issueCampaign(db: Firestore, source: string, expiresAt: Date) {
  const category = channel.parse(source);
  if (!Number.isFinite(expiresAt.getTime()) || expiresAt.getTime() <= Date.now()) {
    throw new Error("A future expiry is required.");
  }
  const code = randomBytes(24).toString("hex");
  const campaign = db.collection(CAMPAIGNS).doc(digest(code));
  await campaign.create({
    channel: category, enabled: true, expiresAt: Timestamp.fromDate(expiresAt), signups: 0,
  });
  return { code, campaignId: campaign.id };
}

export function receiptFor(db: Firestore, uid: string) {
  return db.collection(RECEIPTS).doc(digest("registration:" + uid));
}

export async function countSignup(
  db: Firestore, uid: string, createdAtMs: number, data: unknown,
) {
  const { code } = parseAttribution(data);
  const campaign = db.collection(CAMPAIGNS).doc(digest(code));
  const receipt = receiptFor(db, uid);
  await db.runTransaction(async (tx) => {
    const now = Date.now();
    const age = now - createdAtMs;
    if (!Number.isFinite(age) || age < 0 || age > SIGNUP_WINDOW_MS) return;
    const [previous, record, account] = await tx.getAll(receipt, campaign, db.collection("USER_INFO").doc(uid));
    if (account.get("userMetadata.isDeleted") === true) return;
    const current = record.data();
    if (previous.exists || current?.enabled !== true ||
        !(current.expiresAt instanceof Timestamp) || current.expiresAt.toMillis() <= now ||
        !channel.safeParse(current.channel).success ||
        !Number.isSafeInteger(current.signups) || current.signups < 0) return;

    // No source on the receipt and no account identifier on the campaign.
    tx.create(receipt, { counted: true });
    tx.update(campaign, { signups: FieldValue.increment(1) });
  });
}

export const recordReferral = onCall(async ({ auth, data }) => {
  if (!auth?.uid || auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to continue.");
  }
  const consent = parseAttribution(data);
  const account = await getAuth().getUser(auth.uid);
  if (!account.disabled && account.providerData.length > 0) {
    await countSignup(getFirestore(), auth.uid, Date.parse(account.metadata.creationTime), consent);
  }
  // No campaign validity, counts or prior attribution are disclosed to clients.
  return { received: true };
});
