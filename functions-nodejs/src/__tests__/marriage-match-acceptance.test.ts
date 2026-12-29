import { HttpsError } from "firebase-functions/v2/https";
import {
  nextAcceptance, parseAcceptMatchPayload, parseDeclineMatchPayload, parseUnmatchPayload,
} from "../domains/marriage/match-acceptance";

describe("pair decisions", () => {
  const revision = "a".repeat(64);
  const a = { uid: "memberA", stamp: "a", wali: "guardianA", excluded: [] };
  const b = { uid: "memberB", stamp: "b", wali: "guardianB", excluded: [] };

  it("requires a specific proposal revision", () => {
    expect(parseAcceptMatchPayload({ matchedUserId: " B ", revision, notifyWali: false }).matchedUserId).toBe("B");
    for (const data of [null, {}, { matchedUserId: "b" }, { matchedUserId: "b", revision, notifyWali: 1 },
      { matchedUserId: "b", revision, idempotencyKey: "a".repeat(129) }]) {
      expect(() => parseAcceptMatchPayload(data)).toThrow(HttpsError);
    }
  });

  it("preserves each participant’s notification choice without inferring a wali approval", () => {
    const first = nextAcceptance({ a, b, revision, decision: undefined }, false);
    const second = nextAcceptance({ a: b, b: a, revision, decision: first }, true);
    expect(first.acceptedBy).toEqual([a.uid]);
    expect(second.acceptedBy).toEqual([a.uid, b.uid]);
    expect(second.notify).toEqual([b.uid]);
    expect(second.approvedBy).toEqual([]);
  });

  it("parses decline-match payloads with bounded optional reason", () => {
    expect(parseDeclineMatchPayload({
      revision, matchedUserId: " match-1 ",
      reason: "  Not suitable  ",
      idempotencyKey: " decline-1 ",
    })).toEqual({
      revision, matchedUserId: "match-1",
      reason: "Not suitable",
      idempotencyKey: "decline-1",
    });
  });

  it("rejects malformed decline-match payloads", () => {
    for (const payload of [
      undefined,
      null,
      {},
      { matchedUserId: "" },
      { matchedUserId: "match-1" },
      { revision, matchedUserId: "match-1", reason: "x".repeat(501) },
      { revision, matchedUserId: "match-1", idempotencyKey: "x".repeat(129) },
    ]) {
      expect(() => parseDeclineMatchPayload(payload)).toThrow(HttpsError);
    }
  });

  it("parses unmatch payloads with bounded optional reason", () => {
    expect(parseUnmatchPayload({
      revision, matchedUserId: " match-1 ",
      reason: "  No longer proceeding  ",
      idempotencyKey: " unmatch-1 ",
    })).toEqual({
      revision, matchedUserId: "match-1",
      reason: "No longer proceeding",
      idempotencyKey: "unmatch-1",
    });
  });

  it("rejects malformed unmatch payloads", () => {
    for (const payload of [
      undefined,
      null,
      {},
      { matchedUserId: "" },
      { matchedUserId: "match-1" },
      { revision, matchedUserId: "match-1", reason: "x".repeat(501) },
      { revision, matchedUserId: "match-1", idempotencyKey: "x".repeat(129) },
    ]) {
      expect(() => parseUnmatchPayload(payload)).toThrow(HttpsError);
    }
  });
});
