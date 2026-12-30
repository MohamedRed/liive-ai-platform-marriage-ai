import Stripe from "stripe";
import { paymentFixture } from "./payment-delivery";
import { amount, check, currency } from "./ledger";
import { Receipt, RefundPort } from "./reconcile";

// No configurable API host, network transport or stored credential.
// Exercise the installed SDK's form encoding against an in-memory responder.
export function fixture(respond: (method: string, path: string, params: URLSearchParams,
                                  key: string | null) => object) {
  const stripe = new Stripe("offline-fixture", {
    maxNetworkRetries: 0,
    telemetry: false,
    httpClient: Stripe.createFetchHttpClient(async (url: string, init: RequestInit) => {
      const target = new URL(url);
      const query = init.body ? new URLSearchParams(String(init.body)) : target.searchParams;
      const key = new Headers(init.headers).get("idempotency-key");
      const data = respond(init.method!, target.pathname, query, key);
      return new Response(JSON.stringify(data), { headers: { "content-type": "application/json" } });
    }),
  });

  function checkout(search: string) {
    check(/^[a-f0-9]{32}$/.test(search));
    return stripe.checkout.sessions.create({
      mode: "payment", client_reference_id: search, payment_intent_data: { metadata: { search } },
      success_url: "http://127.0.0.1/complete", cancel_url: "http://127.0.0.1/cancel",
      line_items: [{
        quantity: 1,
        price_data: { unit_amount: amount, currency, product_data: { name: "Managed search" } },
      }],
    }, { idempotencyKey: "checkout-" + search });
  }

  const toReceipt = (r: Stripe.Refund): Receipt => {
    check(typeof r.payment_intent === "string" && !!r.status && !!r.metadata);
    return { id: r.id, payment_intent: r.payment_intent, amount: r.amount,
      currency: r.currency, status: r.status, metadata: r.metadata };
  };
  const port: RefundPort = {
    async find(intent) {
      const page = await stripe.refunds.list({ payment_intent: intent, limit: 2 });
      check(!page.has_more);
      return page.data.map(toReceipt);
    },
    async request(intent, search) {
      const result = await stripe.refunds.create({
        payment_intent: intent, amount, metadata: { search },
      }, { idempotencyKey: "refund-" + search });
      return toReceipt(result);
    },
  };
  return { checkout, port, ...paymentFixture(stripe) };
}
