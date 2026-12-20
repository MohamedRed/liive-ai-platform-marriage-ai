import { HttpsError } from "firebase-functions/v2/https";
import { parseConfirmation } from "../domains/marriage/confirmed-answers";
import {
  requireAuthenticatedUid,
} from "../domains/marriage/request-validation";

describe("marriage callable request validation", () => {
  it("requires an authenticated callable user id", () => {
    expect(requireAuthenticatedUid({ uid: "user-1" })).toBe("user-1");

    expect(() => requireAuthenticatedUid(undefined)).toThrow(HttpsError);
    expect(() => requireAuthenticatedUid(null)).toThrow("You must be logged in");
    expect(() => requireAuthenticatedUid({})).toThrow("You must be logged in");
  });

  const proposal = {
    source: "voice", sessionId: "a93b2e0b-d053-43bc-a488-95d54b117af2",
    confirmed: true, expectedRevision: null, requestId: "7c39e248-f160-40cf-8956-ab18f3fc8613",
    questionId: "q-1", answer: " Faith and character ", question: " What matters? ", section: " Values ",
  };

  it("accepts only explicit confirmation of one complete answer", () => {
    expect(parseConfirmation(proposal)).toEqual({
      ...proposal, answer: "Faith and character", question: "What matters?", section: "Values",
    });
    for (const changed of [
      { confirmed: false }, { confirmed: undefined }, { confirmed: "true" }, { source: "agent" },
      { answer: " " }, { answer: "x".repeat(2001) }, { questionId: "a.b" }, { questionId: "__proto__" },
      { expectedRevision: undefined }, { uid: "someone-else" }, { layer: 42 }, { sessionId: undefined },
      { requestId: "bad" }, { question: "" }, { section: "" },
    ]) expect(() => parseConfirmation({ ...proposal, ...changed })).toThrow(HttpsError);
  });

  it("rejects the obsolete write and unconfirmed profile edits", () => {
    for (const payload of [null, undefined, {}, { questionId: "q", answer: "a", layer: 2 },
      { source: "profile", questionId: "q", answer: "a", expectedRevision: "legacy", requestId: proposal.requestId }]) {
      expect(() => parseConfirmation(payload)).toThrow(HttpsError);
    }
  });
});
