import { validDecision } from "../domains/marriage/pair-evidence";
import { HttpsError } from "firebase-functions/v2/https";
import {
  nextAcceptance, parseAcceptMatchPayload, parseDeclineMatchPayload, parseUnmatchPayload,
} from "../domains/marriage/match-acceptance";

describe("pair decisions", () => {
  const revision = "a".repeat(64);
  const a = { uid: "memberA", stamp: "a", wali: "guardianA", excluded: [] };
  const b = { uid: "memberB", stamp: "b", wali: "guardianB", excluded: [] };

  it("accepts only distinct current roles and decisions in the right order", () => {
    const first = nextAcceptance({ a, b, revision, decision: undefined }, false);
    const second = nextAcceptance({ a: b, b: a, revision, decision: first }, true);
    expect(validDecision(first, b, a)).toBe(true);
    expect(validDecision(second, b, a)).toBe(true);
    expect(validDecision({ ...first, notify: [b.uid] }, a, b)).toBe(false);
    expect(validDecision({ ...first, approvedBy: [a.wali] }, a, b)).toBe(false);
    const approved = { ...second, approvedBy: [b.wali, a.wali] };
    expect(validDecision(approved, b, a)).toBe(true);
    for (const patch of [
      { members: [a.uid, "stranger"] }, { walis: [b.wali, a.wali] }, { members: a.uid + b.uid },
      { acceptedBy: [a.uid, b.uid, b.uid] }, { acceptedBy: a.uid + b.uid }, { approvedBy: a.wali + b.wali },
      { acceptedBy: [b.uid, b.uid] }, { approvedBy: [a.wali, a.uid] }, { approvedBy: [a.wali, a.wali] },
      { notify: a.uid + b.uid }, { closed: "declined" }, { notify: ["stranger"] },
    ]) expect(validDecision({ ...approved, ...patch }, a, b)).toBe(false);
  });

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
