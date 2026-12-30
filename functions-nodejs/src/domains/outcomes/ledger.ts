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

export type Binding = {
  id: string; livemode: boolean; mode: string; client_reference_id: string | null;
  amount_total: number | null; currency: string | null;
};

export function matches(session: Binding, search: string) {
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
