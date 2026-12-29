import { DocumentSnapshot, Timestamp } from "firebase-admin/firestore";
import { environment, policy, Role } from "./evidence";

export function isBound(doc: DocumentSnapshot, role: Role) {
  return doc.get("policy") === policy && doc.get("environment") === environment &&
    doc.get("provider") === "stripe" && doc.get(role) === doc.id &&
    doc.get(role === "userId" ? "waliId" : "userId") === undefined;
}

export function expiresAt(checked: Date) {
  return Date.UTC(checked.getUTCFullYear(), checked.getUTCMonth(), checked.getUTCDate() + 365);
}

export function currentAdult(doc: DocumentSnapshot, role: Role, now = Date.now()) {
  const session = doc.get("sessionId");
  const proof = doc.get("ageProof");
  return isBound(doc, role) && doc.get("status") === "verified" &&
    typeof session === "string" && /^vs_[a-zA-Z0-9]+$/.test(session) &&
    proof?.sessionId === session && Number.isInteger(proof.years) &&
    proof.years >= 18 && proof.years < 120 &&
    proof.checkedAt instanceof Timestamp && proof.checkedAt.toMillis() <= now &&
    now < expiresAt(proof.checkedAt.toDate());
}
