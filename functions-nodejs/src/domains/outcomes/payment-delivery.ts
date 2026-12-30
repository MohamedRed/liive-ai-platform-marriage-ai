import { randomBytes } from "node:crypto";
import { Firestore } from "firebase-admin/firestore";
import Stripe from "stripe";
import { z } from "zod";
import { amount, Binding, check, currency, deadline, instant, matches, sandbox, searchRef } from "./ledger";

const payment = z.object({
  object: z.literal("event"),
  id: z.string().regex(/^evt_[a-zA-Z0-9]{1,128}$/),
  type: z.literal("payment_intent.succeeded"),
  livemode: z.literal(false),
  created: z.number().int().positive(),
  data: z.object({ object: z.object({
    object: z.literal("payment_intent"),
    id: z.string().regex(/^pi_[a-zA-Z0-9]{1,128}$/),
    livemode: z.literal(false),
    status: z.literal("succeeded"),
    amount_received: z.literal(amount),
    currency: z.literal(currency),
    metadata: z.object({ search: z.string().regex(/^[a-f0-9]{32}$/) }),
  }) }),
});

type Envelope = { body: Buffer; signature: string };
type PaidSession = Binding & { payment_status: string; payment_intent: string };

// The key lives only for one in-memory rehearsal. This is not a registered webhook.
export function paymentFixture(stripe: Stripe) {
  const secret = randomBytes(32).toString("hex");
  const tolerance = 300;

  function sign(event: unknown, sentAt: number): Envelope {
    const payload = JSON.stringify(event);
    const timestamp = Math.floor(instant(sentAt) / 1000);
    const signature = stripe.webhooks.generateTestHeaderString({ payload, secret, timestamp });
    return { body: Buffer.from(payload), signature };
  }

  function verify({ body, signature }: Envelope, receivedAt: number) {
    try {
      check(Buffer.isBuffer(body) && body.length <= 256 * 1024 && typeof signature === "string");
      const now = Math.floor(instant(receivedAt) / 1000);
      const stamps = signature.split(",").filter(part => part.startsWith("t="));
      check(stamps.length === 1 && /^t=[0-9]+$/.test(stamps[0]));
      const sent = Number(stamps[0].slice(2));
      check(Number.isSafeInteger(sent) && Math.abs(now - sent) <= tolerance);
      const event = stripe.webhooks.constructEvent(body, signature, secret, tolerance, undefined, receivedAt);
      const result = payment.parse(event);
      check(result.created <= sent && result.created <= now);
      return result;
    } catch {
      // SDK signature errors may contain the raw body or signature.
      throw new Error("Unverified sandbox payment.");
    }
  }

  async function deliver(db: Firestore, session: PaidSession, envelope: Envelope, receivedAt: number) {
    sandbox(db);
    const event = verify(envelope, receivedAt);
    const intent = event.data.object;
    const search = intent.metadata.search;
    matches(session, search);
    check(session.payment_status === "paid" && session.payment_intent === intent.id);
    const ref = searchRef(db, search);
    const paidAt = instant(event.created * 1000);
    const receipts = db.collection("SANDBOX_PAYMENT_RECEIPTS");
    const paymentRef = receipts.doc(intent.id);
    const eventRef = receipts.doc(event.id);
    await db.runTransaction(async tx => {
      const [record, prior, delivered] = await tx.getAll(ref, paymentRef, eventRef);
      check(record.get("session") === session.id);
      if (delivered.exists) check(delivered.get("intent") === intent.id && prior.exists);
      if (prior.exists) {
        check(prior.get("search") === search && record.get("intent") === intent.id && record.get("paidAt") === paidAt);
      } else {
        check(record.get("state") === "checkout");
        tx.create(paymentRef, { search });
        tx.update(ref, { paidAt, settledAt: receivedAt, due: deadline(paidAt), intent: intent.id, state: "paid" });
      }
      if (!delivered.exists) tx.create(eventRef, { intent: intent.id });
    });
  }

  return { sign, verify, deliver };
}
