import { Firestore, Query, Timestamp } from "firebase-admin/firestore";
import { LEGACY_COLLECTIONS as tables } from "@livve-1/database-types";
import { ownedEvidence, retireMatching } from "./matching-removal";
import { refreshLinkedParticipants } from "./refresh";
import { receiptFor } from "./referrals";
import { retiredPreferenceRevisions } from "./partner-preferences";

const pageSize = 100;

// Replay each page transactionally. A failed job can run again without
// removing a replacement invitation or issuing duplicate refresh requests.
async function clearOwned(db: Firestore, query: Query) {
  while (await db.runTransaction(async tx => {
    const page = await tx.get(query.limit(pageSize));
    for (const row of page.docs) tx.delete(row.ref);
    return page.size === pageSize;
  })) continue;
}

async function revokeLinks(db: Firestore, uid: string, role: "userId" | "waliId") {
  const query = db.collection(tables.USER_WALI_RELATION_VERIFICATIONS)
    .where(role, "==", uid).where("status", "==", "verified").limit(pageSize);
  while (await db.runTransaction(async tx => {
    const page = await tx.get(query);
    const now = Timestamp.now();
    const affected = new Set<string>();
    for (const row of page.docs) {
      const participant = row.get("userId");
      if (role === "waliId" && typeof participant === "string" && participant && !participant.includes("/") &&
          row.id === participant + "_" + uid && participant !== uid) affected.add(participant);
    }
    await refreshLinkedParticipants(tx, db, [...affected], now);
    for (const row of page.docs) tx.set(row.ref, { status: "revoked", updatedAt: now });
    return page.size === pageSize;
  })) continue;
}

export async function closeDeletedAccount(db: Firestore, uid: string) {
  const receipt = receiptFor(db, uid);
  if (process.env.JM_IDENTITY_ENVIRONMENT !== "sandbox") {
    // Existing attribution lifecycle for installations outside the isolated pilot.
    await receipt.delete();
    return;
  }
  const profile = db.collection(tables.USER_INFO).doc(uid);
  await db.runTransaction(async tx => {
    const account = await tx.get(profile);
    const now = Timestamp.now();
    await retireMatching(tx, db, uid, now);
    if (account.get("userMetadata.isDeleted") === true && account.get("revokedAt")) return;
    // Keep the revocation marker so delayed signup work cannot recreate the owner.
    tx.set(profile, { userMetadata: { isDeleted: true }, revokedAt: now });
    for (const name of [
      tables.QUESTIONS_ANSWERS, tables.USER_SETTINGS, tables.MATCHES, tables.IDENTITY_VERIFICATIONS,
      tables.WALI_INFO, "IDENTITY_STATUS", "WALI_INVITATIONS", "VOICE_INTERVIEWS",
      "NEXT_QUESTION_SUGGESTIONS", "MARRIAGE_PROFILE_SUMMARIES", "ANSWER_REVISIONS",
    ]) tx.delete(db.collection(name).doc(uid));
    tx.delete(receipt);
  });

  // The account and identity change above already invalidate both sides of
  // every affected introduction, even when subsequent cleanup is interrupted.
  await revokeLinks(db, uid, "userId");
  await revokeLinks(db, uid, "waliId");
  await clearOwned(db, db.collection("WALI_INVITATIONS").where("waliId", "==", uid));
  await clearOwned(db, db.collection("ID_SESSION_OWNERS").where("uid", "==", uid));
  await clearOwned(db, retiredPreferenceRevisions(profile));
  await clearOwned(db, db.collection(tables.QA_EDIT_LOGS).where("userId", "==", uid));
  await clearOwned(db, db.collection("MATCHING_EVENT_OUTBOX").where("userId", "==", uid));
  // Generation and candidate documents survive deletion of their parent.
  await db.recursiveDelete(ownedEvidence(db, uid));
}
