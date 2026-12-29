import { Firestore } from "firebase-admin/firestore";
import { amount, check, currency, day, deadline, instant, searchRef } from "./ledger";

export type Receipt = {
  id: string; payment_intent: string; amount: number; currency: string;
  status: string; metadata: { search?: string };
};

export type RefundPort = {
  find: (intent: string) => Promise<Receipt[]>;
  request: (intent: string, search: string) => Promise<Receipt>;
};

// Reserve the obligation before calling the sandbox. A lost reply must never
// turn into a second refund or a second idempotency key.
export async function reconcile(db: Firestore, search: string, now: number, port: RefundPort) {
  const ref = searchRef(db, search);
  instant(now);
  const work = await db.runTransaction(async tx => {
    const state = await tx.get(ref);
    const due = deadline(state.get("paidAt"));
    check(state.get("due") === due);
    if (state.get("state") === "confirmed") {
      const outcome = state.get("outcome");
      check(typeof outcome === "string" && /^[a-f0-9]{64}$/.test(outcome));
      const pair = await tx.get(db.collection("SANDBOX_OUTCOMES").doc(outcome));
      const first = instant(pair.get("confirmedMarriage0"));
      const second = instant(pair.get("confirmedMarriage1"));
      check(pair.get("search") === search && first >= state.get("paidAt") && second >= state.get("paidAt") &&
        Math.max(first, second) === state.get("confirmedAt") && state.get("confirmedAt") <= due);
      return { result: "confirmed" } as const;
    }
    if (state.get("state") === "refunded") return { result: "refunded" } as const;
    const intent: string = state.get("intent");
    check(/^pi_[a-zA-Z0-9]+$/.test(intent) && ["paid", "refunding"].includes(state.get("state")));
    if (now <= due) return { result: "waiting" } as const;
    const first = state.get("state") === "paid";
    const started = first ? now : instant(state.get("refundStartedAt"));
    if (first) tx.update(ref, { state: "refunding", refundStartedAt: now });
    return { intent, started, known: state.get("refundId") } as const;
  });

  if (work.result) return work.result;
  const refunds = await port.find(work.intent);
  if (refunds.length > 1) return "review";
  if (!refunds.length && (work.known || now < work.started || now - work.started >= day - 3600000)) {
    return "review";
  }
  const receipt = refunds.length ? refunds[0] : await port.request(work.intent, search);
  check(receipt.amount === amount && receipt.currency === currency && receipt.payment_intent === work.intent &&
    receipt.metadata.search === search && /^re_[a-zA-Z0-9]+$/.test(receipt.id));
  if (receipt.status !== "succeeded" && receipt.status !== "pending") return "review";
  return db.runTransaction(async tx => {
    const latest = await tx.get(ref);
    check(latest.get("intent") === work.intent &&
      (latest.get("refundId") === undefined || latest.get("refundId") === receipt.id));
    if (latest.get("state") === "refunded") return "refunded";
    check(latest.get("state") === "refunding");
    const succeeded = receipt.status === "succeeded";
    tx.update(ref, { state: succeeded ? "refunded" : "refunding", refundId: receipt.id });
    return succeeded ? "refunded" : "pending";
  });
}
