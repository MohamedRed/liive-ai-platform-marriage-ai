import { deadline, sandbox } from "../domains/outcomes/ledger";
import { fixture } from "../domains/outcomes/stripe-fixture";

describe("six calendar months from payment in UTC", () => {
  test.each([
    ["2023-08-31", "2024-02-29"], ["2024-08-30", "2025-02-28"],
    ["2025-01-31", "2025-07-31"], ["2025-03-31", "2025-09-30"],
    ["2024-02-29", "2024-08-29"], ["2025-12-20", "2026-06-20"],
  ])("%s through %s", (start, end) => {
    const clock = "T23:59:58.456Z";
    expect(new Date(deadline(Date.parse(start + clock))).toISOString()).toBe(end + clock);
  });

  test.each([0, NaN, -1, 1.5, Infinity, Number.MAX_SAFE_INTEGER])("rejects invalid instant %s", ms => {
    expect(() => deadline(ms)).toThrow();
  });

  it("refuses a different project", () => {
    expect(() => sandbox({ projectId: "other" } as never)).toThrow();
  });
});

test("the offline Stripe SDK transmits the fixed price, purpose and retry keys", async () => {
  const search = "a".repeat(32);
  const calls: Array<[string, string, URLSearchParams, string | null]> = [];
  const stripe = fixture((method, path, params, key) => {
    calls.push([method, path, params, key]);
    if (method === "GET") return { data: [], has_more: false };
    return { id: "re_1", amount: 10000, currency: "eur", payment_intent: "pi_2",
      status: "succeeded", metadata: { search } };
  });
  await stripe.checkout(search);
  expect(await stripe.port.find("pi_2")).toEqual([]);
  expect((await stripe.port.request("pi_2", search)).status).toBe("succeeded");
  expect(calls.map(([method, path, , key]) => [method, path, key])).toEqual([
    ["POST", "/v1/checkout/sessions", "checkout-" + search],
    ["GET", "/v1/refunds", null],
    ["POST", "/v1/refunds", "refund-" + search],
  ]);
  const [checkout, list, refund] = calls.map(row => Object.fromEntries(row[2]));
  expect(checkout).toMatchObject({
    client_reference_id: search, "payment_intent_data[metadata][search]": search,
    "line_items[0][quantity]": "1", "line_items[0][price_data][currency]": "eur",
    "line_items[0][price_data][unit_amount]": "10000", mode: "payment",
  });
  expect(list).toEqual({ payment_intent: "pi_2", limit: "2" });
  expect(refund).toEqual({ payment_intent: "pi_2", amount: "10000", "metadata[search]": search });
});
