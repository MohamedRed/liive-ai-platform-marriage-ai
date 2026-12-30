import { randomBytes } from "node:crypto";
import { FieldValue, Firestore, getFirestore, Timestamp, Transaction } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as tables, RelationshipType } from "@livve-1/database-types";
import { z } from "zod";
import { verifiedContact } from "../users/contact";
import { currentAdult } from "../identity-verification/freshness";
import { proofFor, subject } from "../identity-verification/store";
import { refreshLinkedParticipants, requestRefresh } from "../users/refresh";
import { requireAuthenticatedUid } from "./request-validation";
import { digest, validId } from "./pair-evidence";
import { buildVerifiedWaliRelationPayload, isRelationshipType } from "./wali-verification";
import { adult, assignments, ensure, invitations, links, single, unexpired, version } from "./wali-records";

const code = z.string().regex(/^[A-Za-z0-9_-]{24}$/);
const reference = z.string().regex(/^[a-f0-9]{64}$/);
const relationship = z.nativeEnum(RelationshipType);
const command = z.discriminatedUnion("action", [
  z.object({ action: z.literal("list") }).strict(),
  z.object({ action: z.literal("invite"), relationship }).strict(),
  z.object({ action: z.literal("claim"), code, relationship, waliOnly: z.literal(true) }).strict(),
  z.object({ action: z.literal("attest"), reference, confirmRelationship: z.literal(true) }).strict(),
  z.object({ action: z.literal("confirm"), reference, code, confirmRelationship: z.literal(true) }).strict(),
  z.object({ action: z.literal("remove"), reference }).strict(),
]);
type Command = z.infer<typeof command>;
const challenge = () => randomBytes(18).toString("base64url");

async function invite(db: Firestore, tx: Transaction, uid: string, relation: RelationshipType) {
  const participantProof = await adult(db, tx, uid, "userId");
  await single(db, tx, uid);
  const ref = invitations(db).doc(uid);
  ensure(!unexpired(await tx.get(ref)));
  const value = challenge();
  tx.set(ref, {
    participantProof, relationship: relation, inviteHash: digest(value),
    expiresAt: Timestamp.fromMillis(Date.now() + 86400000),
  });
  return { code: value };
}

async function unusedParticipant(db: Firestore, tx: Transaction, uid: string) {
  const [profile, qa] = await tx.getAll(db.collection(tables.USER_INFO).doc(uid),
    db.collection(tables.QUESTIONS_ANSWERS).doc(uid));
  return !profile.get("matching.enabled") && !profile.get("preferences") &&
    !Object.keys(qa.get("questions") ?? {}).length;
}

async function claim(db: Firestore, tx: Transaction, uid: string, data: Extract<Command, { action: "claim" }>) {
  const pending = await tx.get(invitations(db).where("inviteHash", "==", digest(data.code)).limit(2));
  ensure(pending.size === 1);
  const row = pending.docs[0];
  ensure(row.id !== uid && !row.get("waliId") && row.get("relationship") === data.relationship);
  ensure(await adult(db, tx, row.id, "userId") === row.get("participantProof"));
  await single(db, tx, row.id);
  const role = await subject(db, uid, tx);
  if (role === "userId") {
    await single(db, tx, uid);
    ensure(!(await tx.get(proofFor(db, uid))).exists && await unusedParticipant(db, tx, uid));
    tx.create(db.collection(tables.WALI_INFO).doc(uid), { waliId: uid, createdAt: Timestamp.now() });
    tx.set(db.collection("IDENTITY_STATUS").doc(uid), { role: "waliId", status: "start" });
  }
  ensure(unexpired(row));
  tx.update(row.ref, { waliId: uid, inviteHash: FieldValue.delete() });
  return {};
}

async function confirm(db: Firestore, tx: Transaction, uid: string, data: Extract<Command, { action: "confirm" }>) {
  const row = await tx.get(invitations(db).doc(uid));
  ensure(row.exists && version(row) === data.reference && row.get("responseHash") === digest(data.code));
  const wali = row.get("waliId");
  const relation = row.get("relationship");
  ensure(validId(wali) && uid !== wali && isRelationshipType(relation));
  ensure(await adult(db, tx, uid, "userId") === row.get("participantProof"));
  ensure(await adult(db, tx, wali, "waliId") === row.get("waliProof"));
  await single(db, tx, uid);
  const ref = links(db).doc(uid + "_" + wali);
  const old = await tx.get(ref);
  ensure(!old.exists || (old.get("userId") === uid && old.get("waliId") === wali && old.get("status") === "revoked"));
  const now = Timestamp.now();
  ensure(unexpired(row));
  tx.set(ref, {
    ...buildVerifiedWaliRelationPayload(uid, wali, relation, now),
    method: "sandbox-mutual-attestation-v1", waliConfirmedAt: row.get("waliConfirmedAt"),
  });
  tx.delete(row.ref);
  requestRefresh(tx, db, uid, now);
  return {};
}

async function manage(db: Firestore, tx: Transaction, uid: string, data: Command, contact: boolean) {
  if (data.action !== "list" && data.action !== "remove") ensure(contact);
  if (data.action === "invite") return invite(db, tx, uid, data.relationship);
  if (data.action === "claim") return claim(db, tx, uid, data);
  if (data.action === "confirm") return confirm(db, tx, uid, data);
  const role = await subject(db, uid, tx);
  const rows = await assignments(db, tx, uid, role);
  if (data.action === "list") {
    const wali = role === "waliId";
    const proof = await tx.get(proofFor(db, uid));
    const verified = currentAdult(proof, role);
    const canClaim = contact && (wali || (!rows.length && !proof.exists && await unusedParticipant(db, tx, uid)));
    return { wali, verified, canClaim, assignments: rows.map(item => item.view) };
  }
  const chosen = rows.find(item => item.view.reference === data.reference);
  ensure(chosen);
  const { row, view } = chosen;
  const linked = view.stage === "linked";
  if (data.action === "remove") {
    if (linked) {
      const now = Timestamp.now();
      await refreshLinkedParticipants(tx, db, [row.get("userId")], now);
      tx.update(row.ref, { status: "revoked", updatedAt: now });
    } else tx.delete(row.ref);
    return {};
  }
  ensure(!linked && row.get("waliId") === uid);
  ensure(await adult(db, tx, row.id, "userId") === row.get("participantProof"));
  const waliProof = await adult(db, tx, uid, "waliId");
  ensure(unexpired(row));
  const value = challenge();
  tx.update(row.ref, { responseHash: digest(value), waliProof, waliConfirmedAt: Timestamp.now() });
  return { code: value };
}

export const manageWali = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  const input = command.safeParse(request.data);
  if (!input.success) throw new HttpsError("invalid-argument", "Invalid wali request.");
  ensure(validId(uid) && process.env.JM_IDENTITY_ENVIRONMENT === "sandbox");
  const db = getFirestore();
  const contact = verifiedContact(request.auth?.token);
  return db.runTransaction(tx => manage(db, tx, uid, input.data, contact));
});
