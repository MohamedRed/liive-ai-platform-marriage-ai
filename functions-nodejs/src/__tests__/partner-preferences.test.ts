import { randomUUID } from "node:crypto";
import { Timestamp, DocumentSnapshot } from "firebase-admin/firestore";
import { describe, expect, it } from "@jest/globals";
import { currentAdult, expiresAt } from "../domains/identity-verification/freshness";
import { parsePreferences, setPartnerPreferences } from "../domains/users/partner-preferences";

const checked = new Date("2028-02-29T23:59:59Z");
const end = Date.parse("2029-02-28T00:00:00Z");
const proof = { sessionId: "vs_test", years: 28, checkedAt: Timestamp.fromDate(checked) };

function subject(data: Record<string, unknown>) {
  const fields: Record<string, unknown> = {
    userId: "member", sessionId: proof.sessionId, environment: "sandbox", provider: "stripe",
    policy: "stripe-document-v1", status: "verified", ageProof: proof, ...data,
  };
  return { id: "member", get: (field: string) => fields[field] } as DocumentSnapshot;
}

describe("adult evidence", () => {
  it("expires at the beginning of UTC day 365 including a leap day", () => {
    expect(expiresAt(checked)).toBe(end);
    expect(currentAdult(subject({}), "userId", checked.getTime() - 1)).toBe(false);
    expect(currentAdult(subject({}), "userId", checked.getTime())).toBe(true);
    expect(currentAdult(subject({}), "userId", end - 1)).toBe(true);
    expect(currentAdult(subject({}), "userId", end)).toBe(false);
  });

  it("rejects mismatched roles, malformed evidence and revocation", () => {
    for (const change of [{ waliId: "member" }, { userId: "other" }, { status: "redacted" },
      { sessionId: "vs_other" }, { ageProof: null }, { environment: "live" },
      { ageProof: { ...proof, years: 17 } }, { ageProof: { ...proof, checkedAt: checked } }]) {
      expect(currentAdult(subject(change), "userId", end - 1)).toBe(false);
    }
  });
});

describe("partner preferences", () => {
  const geography = { home: "uppsala", maxDistanceKm: 0, relocateTo: ["stockholm"], acceptIncoming: false };
  const input = { requestId: randomUUID(), expectedRevision: null, ageRange: { min: 18, max: 18 }, geography };

  it("accepts inclusive bounds and rejects unrecognized or contradictory input", () => {
    expect(parsePreferences(input)).toEqual(input);
    for (const patch of [{ age: 30 }, { enabled: true }, { userId: "someone" }, { campaign: "test" },
      { ageRange: { min: 17, max: 32 } }, { ageRange: { min: 30, max: 28 } },
      { ageRange: { min: 18, max: 120 } }, { ageRange: { min: "18", max: 29 } }]) {
      expect(() => parsePreferences({ ...input, ...patch })).toThrow();
    }
    for (const geo of [{ home: "unknown" }, { relocateTo: ["uppsala"] }, { acceptIncoming: 1 },
      { maxDistanceKm: -1 }, { maxDistanceKm: 0.5 }, { maxDistanceKm: 1001 }, { latitude: 0 }]) {
      expect(() => parsePreferences({ ...input, geography: { ...geography, ...geo } })).toThrow();
    }
  });

  it("requires a signed-in account", async () => {
    for (const auth of [undefined, { uid: "one", token: { firebase: { sign_in_provider: "anonymous" } } }]) {
      await expect(setPartnerPreferences.run({ auth, data: input } as any))
        .rejects.toMatchObject({ code: "unauthenticated" });
    }
  });
});
