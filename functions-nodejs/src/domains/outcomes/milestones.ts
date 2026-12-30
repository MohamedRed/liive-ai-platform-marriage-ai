import { Firestore } from "firebase-admin/firestore";
import { approvedPair, digest, validId } from "../marriage/pair-evidence";
import { check, deadline, instant, sandbox, searchRef } from "./ledger";

type Pair = { actor: string; other: string; revision: string };
type Event = { type: "introduced" | "met" | "progressed" } |
  { type: "confirmedMarriage"; confirm: true } |
  { type: "feedback"; consent: "feedback-v1"; helpful: boolean };

export function introduction(db: Firestore, { actor, other, revision }: Pair, search?: string) {
  sandbox(db);
  check(validId(actor) && validId(other) && actor !== other && /^[a-f0-9]{64}$/.test(revision));
  const id = digest(JSON.stringify([[actor, other].sort(), revision, search ?? null]));
  return db.collection("SANDBOX_OUTCOMES").doc(id);
}

// The caller provides the authenticated actor and a trusted synthetic clock.
// Keep a paid search separate from the same couple's unrelated introductions.
export async function record(db: Firestore, pair: Pair, event: Event, at: number, search?: string) {
  const ref = introduction(db, pair, search);
  const paid = search === undefined ? null : searchRef(db, search);
  const { actor, other, revision } = pair;
  instant(at);
  return db.runTransaction(async tx => {
    const approved = await approvedPair(db, tx, actor, other);
    check(approved.revision === revision);
    const existing = await tx.get(ref);
    const account = paid && await tx.get(paid);
    const members = [actor, other].sort();
    const slot = members.indexOf(actor);
    if (account) {
      check(members.includes(account.get("owner")) && ["paid", "confirmed"].includes(account.get("state")) &&
        at >= instant(account.get("settledAt")) && account.get("settledAt") >= instant(account.get("paidAt")) &&
        account.get("due") === deadline(account.get("paidAt")));
    }
    if (event.type === "introduced") {
      if (existing.exists) return;
      if (account) check(at <= account.get("due") && account.get("state") === "paid");
      tx.create(ref, { members, revision, search: search ?? null, introducedAt: at });
      return;
    }
    check(existing.exists && existing.get("revision") === revision && at >= instant(existing.get("introducedAt")));
    if (event.type === "feedback") {
      check(event.consent === "feedback-v1" && typeof event.helpful === "boolean");
      const feedback = db.collection("SANDBOX_FEEDBACK").doc(digest(JSON.stringify([ref.id, actor])));
      const prior = await tx.get(feedback);
      if (prior.exists) {
        check(prior.get("helpful") === event.helpful);
        return;
      }
      tx.create(feedback, { actor, outcome: ref.id, helpful: event.helpful, consent: event.consent, at });
      return;
    }
    const marriage = event.type === "confirmedMarriage";
    check(event.type === "met" || event.type === "progressed" || (marriage && event.confirm === true));
    const key = event.type + slot;
    if (existing.get(key) !== undefined) return;
    if (event.type === "progressed") check(at >= instant(existing.get("met" + slot)));
    const prior = existing.get(event.type + (1 - slot));
    const values: Record<string, number> = { [key]: at };
    if (prior !== undefined) {
      const bothAt = Math.max(at, instant(prior));
      values[event.type + "At"] = bothAt;
      if (marriage && account && paid && bothAt <= account.get("due")) {
        check(account.get("state") === "paid");
        tx.update(paid, { state: "confirmed", outcome: ref.id, confirmedAt: bothAt });
      }
    }
    tx.update(ref, values);
  });
}

// Withdrawal stays available after contact ends. Leave a marker so delayed retries cannot re-enrol.
export async function withdrawFeedback(db: Firestore, pair: Pair, search?: string) {
  const outcome = introduction(db, pair, search);
  const id = digest(JSON.stringify([outcome.id, pair.actor]));
  await db.collection("SANDBOX_FEEDBACK").doc(id).set({ withdrawn: true });
}
