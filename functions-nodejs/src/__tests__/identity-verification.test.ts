import { describe, expect, it } from "@jest/globals";
import Stripe from "stripe";
import { ageAtVerification, decision, hostedUrl, Session } from "../domains/identity-verification/evidence";
import { signedEvent } from "../domains/identity-verification/sessions";
import { createIdentityVerificationSession } from "../domains/identity-verification";

const now = new Date("2026-03-01T00:00:00.000Z");
const dob = { year: 2008, month: 3, day: 1 };

describe("verified birth data", () => {
  it("uses calendar birthdays in UTC, including leap days", () => {
    expect(ageAtVerification(dob, now)).toBe(18);
    expect(ageAtVerification(dob, new Date(now.getTime() - 1))).toBe(17);
    const leap = { year: 2008, month: 2, day: 29 };
    expect(ageAtVerification(leap, new Date(now.getTime() - 1))).toBe(17);
    expect(ageAtVerification(leap, now)).toBe(18);
  });

  it("rejects impossible, missing, malformed and future dates", () => {
    for (const invalid of [null, undefined, { ...dob, month: 13 }, { ...dob, day: 0 },
      { ...dob, year: null }, { ...dob, year: 2027 }, { ...dob, year: 2008.1 },
      { year: 2007, month: 2, day: 29 }]) {
      expect(ageAtVerification(invalid, now)).toBeNull();
    }
  });

  it("keeps only age evidence from verified sessions", () => {
    const session = { id: "vs_fixture", status: "verified", verified_outputs: { dob } } as Session;
    expect(decision(session, now)).toEqual({
      status: "verified", ageProof: { sessionId: session.id, years: 18, checkedAt: now },
    });
    expect(decision(session, new Date(now.getTime() - 1))).toEqual({ status: "underage" });
    expect(decision({ ...session, verified_outputs: null }, now)).toEqual({ status: "incomplete" });
    expect(decision({ ...session, status: "processing" }, now)).toEqual({ status: "processing" });
    expect(decision({ ...session, redaction: { status: "processing" } }, now)).toEqual({ status: "redacted" });
  });
});

describe("verification boundaries", () => {
  it("rejects anonymous, unverified and role-forging callers before provider access", async () => {
    for (const auth of [undefined, { uid: "one", token: {} },
      { uid: "one", token: { firebase: { sign_in_provider: "anonymous" }, email_verified: true } }]) {
      await expect(createIdentityVerificationSession.run({ auth, data: {} } as any))
        .rejects.toMatchObject({ code: "unauthenticated" });
    }
    await expect(createIdentityVerificationSession.run({
      auth: { uid: "one", token: { email_verified: true } }, data: { isProvidedWaliInfo: true },
    } as any)).rejects.toMatchObject({ code: "invalid-argument" });
  });

  it("authenticates the original bytes and rejects live events", () => {
    const stripe = new Stripe("sk_test_fixture", { telemetry: false });
    const secret = "whsec_fixture";
    for (const livemode of [false, true]) {
      const payload = JSON.stringify({ id: "evt_fixture", livemode });
      const signature = stripe.webhooks.generateTestHeaderString({ payload, secret });
      const verify = () => signedEvent(stripe, Buffer.from(payload), signature, secret);
      if (livemode) expect(verify).toThrow();
      else expect(verify().id).toBe("evt_fixture");
      expect(() => signedEvent(stripe, Buffer.from(payload + " "), signature, secret)).toThrow();
      expect(() => signedEvent(stripe, Buffer.from(payload), undefined, secret)).toThrow();
    }
  });

  it("only returns secure Stripe-hosted verification links", () => {
    expect(hostedUrl("https://verify.stripe.com/start/test")).toBe("https://verify.stripe.com/start/test");
    for (const url of [null, "http://verify.stripe.com", "https://verify.stripe.com.example.org",
      "https://verify.stripe.com@evil.example", "https://user@verify.stripe.com"]) {
      expect(() => hostedUrl(url)).toThrow();
    }
  });
});
