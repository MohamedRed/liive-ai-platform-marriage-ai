import { Firestore } from "firebase-admin/firestore";
import { validId } from "../marriage/pair-evidence";

export const amount = 10000;
export const currency = "eur";
export const day = 86_400_000;

export function check(ok: unknown): asserts ok {
  if (!ok) throw new Error("Sandbox record unavailable.");
}

export function sandbox(db: Firestore) {
  check(process.env.FIRESTORE_EMULATOR_HOST === "127.0.0.1:8876" &&
    "projectId" in db && db.projectId === "demo-just-married");
}

export function instant(ms: number) {
  check(Number.isSafeInteger(ms) && ms > 0 && ms < Date.UTC(9999, 0, 1));
  return ms;
}

export function deadline(paidAt: number) {
  const date = new Date(instant(paidAt));
  const originalDay = date.getUTCDate();
  date.setUTCDate(1);
  date.setUTCMonth(date.getUTCMonth() + 6);
  const end = new Date(date);
  end.setUTCMonth(end.getUTCMonth() + 1, 0);
  date.setUTCDate(Math.min(originalDay, end.getUTCDate()));
  return date.getTime();
}

export function searchRef(db: Firestore, search: string) {
  sandbox(db);
  check(typeof search === "string" && /^[a-f0-9]{32}$/.test(search));
  return db.collection("SANDBOX_SEARCHES").doc(search);
}

type Binding = {
  id: string; livemode: boolean; mode: string; client_reference_id: string | null;
  amount_total: number | null; currency: string | null;
};

function matches(session: Binding, search: string) {
  check(session.livemode === false && session.mode === "payment" && /^cs_test_[a-zA-Z0-9]+$/.test(session.id) &&
    session.client_reference_id === search && session.amount_total === amount && session.currency === currency);
}

// Only the server-side fixture can create the checkout binding and supply settlement evidence.
export async function bindCheckout(db: Firestore, owner: string, search: string, session: Binding) {
  const ref = searchRef(db, search);
  matches(session, search);
  check(validId(owner));
  await db.runTransaction(async tx => {
    const existing = await tx.get(ref);
    if (existing.exists) {
      check(existing.get("owner") === owner && existing.get("session") === session.id);
      return;
    }
    tx.create(ref, { owner, session: session.id, state: "checkout" });
  });
}

export type Payment = {
  type: string; livemode: boolean; created: number;
  data: { object: {
    id: string; livemode: boolean; status: string; amount_received: number; currency: string;
    metadata: { search?: string };
  }};
};

export async function settle(db: Firestore, search: string,
  session: Binding & { payment_status: string; payment_intent: string }, event: Payment) {
  const ref = searchRef(db, search);
  matches(session, search);
  const payment = event.data.object;
  check(session.payment_status === "paid" && session.payment_intent === payment.id &&
    event.livemode === false && event.type === "payment_intent.succeeded" &&
    payment.livemode === false && payment.status === "succeeded" && /^pi_[a-zA-Z0-9]+$/.test(payment.id) &&
    payment.metadata.search === search && payment.amount_received === amount && payment.currency === currency &&
    Number.isSafeInteger(event.created));
  const paidAt = instant(event.created * 1000);
  const receipt = db.collection("SANDBOX_PAYMENT_RECEIPTS").doc(payment.id);
  return db.runTransaction(async tx => {
    const [record, prior] = await tx.getAll(ref, receipt);
    check(record.get("session") === session.id);
    if (prior.exists) {
      check(prior.get("search") === search && record.get("intent") === payment.id && record.get("paidAt") === paidAt);
      return;
    }
    check(record.get("state") === "checkout");
    tx.create(receipt, { search });
    tx.update(ref, { paidAt, due: deadline(paidAt), intent: payment.id, state: "paid" });
  });
}
