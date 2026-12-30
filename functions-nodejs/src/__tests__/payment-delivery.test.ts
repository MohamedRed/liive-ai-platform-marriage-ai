import { fixture } from "../domains/outcomes/stripe-fixture";

const offline = () => fixture(() => { throw new Error("Unexpected payment request"); });
const clock = Date.UTC(2024, 1, 29);
const event = {
  id: "evt_1", object: "event", type: "payment_intent.succeeded", created: clock / 1000, livemode: false,
  data: { object: {
    id: "pi_1", object: "payment_intent", amount_received: 10000, currency: "eur", status: "succeeded",
    livemode: false, metadata: { search: "a".repeat(32) },
  } },
};

describe("offline payment event delivery", () => {
  const vendor = offline();
  const signed = vendor.sign(event, clock);

  it("verifies the raw body and rejects other senders and altered bytes without echoing them", () => {
    expect(vendor.verify(signed, clock)).toEqual(event);
    const changed = Buffer.concat([signed.body, Buffer.from(" ")]);
    for (const bad of [
      offline().sign(event, clock), { ...signed, body: changed }, { ...signed, signature: "" },
      { ...signed, signature: signed.signature + ",t=1" }, { ...signed, body: Buffer.alloc(262145) },
    ]) {
      expect(() => vendor.verify(bad, clock)).toThrow(/^Unverified sandbox payment\.$/);
    }
  });

  it("limits both directions of clock skew and keeps the original payment time on delayed delivery", () => {
    expect(vendor.verify(signed, clock + 300000)).toEqual(event);
    expect(() => vendor.verify(signed, clock + 301000)).toThrow();
    expect(() => vendor.verify(vendor.sign(event, clock + 301000), clock)).toThrow();
    const later = clock + 3 * 86400000;
    expect(vendor.verify(vendor.sign(event, later), later).created).toBe(clock / 1000);
  });

  it.each([
    { livemode: true }, { object: "other" }, { type: "payment_intent.payment_failed" },
    { created: clock / 1000 + 1 }, { id: "evt_1/other" }, { data: {} }, { created: 1.25 },
    { data: { object: { ...event.data.object, object: "charge" } } },
  ])("rejects a signed but invalid event %#", patch => {
    expect(() => vendor.verify(vendor.sign({ ...event, ...patch }, clock), clock)).toThrow();
  });

  it("strips unrelated data after signature verification", () => {
    const data = { object: { ...event.data.object, metadata: { ...event.data.object.metadata, extra: "omit" } } };
    expect(vendor.verify(vendor.sign({ ...event, extra: "omit", data }, clock), clock)).toEqual(event);
  });
});
