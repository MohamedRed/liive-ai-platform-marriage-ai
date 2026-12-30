import { participantConstraints, reciprocal, Constraints } from "../domains/users/partner-constraints";
import { proposalFor } from "../domains/marriage/proposals";

const geography = { home: "uppsala", maxDistanceKm: 64, relocateTo: [], acceptIncoming: false };
const preferences = { geography, ageRange: { min: 28, max: 29 } };

function read(fields: Record<string, unknown>, afterMidnight = false) {
  return participantConstraints({ get: key => fields[key] }, 28, afterMidnight);
}

function check(a: Constraints, b: Constraints, expected: boolean) {
  expect(reciprocal(a, b)).toBe(expected);
  expect(reciprocal(b, a)).toBe(expected);
}

describe("reciprocal introduction checks", () => {
  const local = read({ preferences, gender: "male", lookingFor: ["female"] })!;
  const other = read({ preferences: { ...preferences, geography: { ...geography, home: "stockholm" } },
    "personalInfo.gender": "Woman", "preferences.lookingFor": " m; man " })!;

  it("uses verified age bounds on both sides, including the first UTC midnight", () => {
    const strict = { ...local, ageRange: { min: 28, max: 28 } };
    check(strict, other, true);
    const later = read({ preferences, gender: "f", age: 28, ageUpperBound: 28 }, true)!;
    check(strict, later, false);
    check(local, later, true);
    check({ ...local, ageRange: { min: 29, max: 40 } }, later, false);
    check({ ...local, upper: 30 }, other, false);
  });

  it("requires both distance limits or an accepted move in one direction", () => {
    check(local, other, true);
    const shorter = { ...local, geography: { ...local.geography, maxDistanceKm: 63 } };
    check(shorter, other, false);
    const visitor: Constraints = { ...shorter, geography: { ...shorter.geography, relocateTo: ["stockholm"] } };
    check(visitor, other, false);
    check(visitor, { ...other, geography: { ...other.geography, acceptIncoming: true } }, true);
    check({ ...visitor, geography: { ...visitor.geography, acceptIncoming: true } }, other, false);
    check({ ...shorter, geography: { ...shorter.geography, maxDistanceKm: 0 } },
      { ...other, geography: local.geography }, true);
  });

  it("retains reciprocal gender constraints, including legacy fields", () => {
    check(local, { ...other, lookingFor: ["female"] }, false);
    check(local, { ...other, gender: "" }, false);
    check(read({ preferences, sex: "M", "marriagePreferences.gender": "Women" })!, other, true);
    check(read({ preferences })!, read({ preferences })!, true);
  });

  it("rejects malformed or incomplete evidence", () => {
    for (const value of [undefined, {}, { ...preferences, ageRange: { min: 28, max: 27 } },
      { ...preferences, geography: { ...geography, relocateTo: ["uppsala"] } },
      { ...preferences, geography: { ...geography, home: "unknown" } },
      { ...preferences, geography: { ...geography, acceptIncoming: "true" } },
    ]) expect(read({ preferences: value })).toBeNull();
    expect(read({ preferences, lookingFor: [{}] })).toBeNull();
  });

  it("rejects ambiguous or invalid rankings even if both version stamps are current", () => {
    const row = { id: "a", participantStamp: "b".repeat(64), candidateStamp: "c".repeat(64), ai_score: 0 };
    expect(proposalFor([row], "a")).toEqual(row);
    for (const value of [NaN, Infinity, -1, 101, "80", undefined]) {
      const bad = { ...row, ai_score: value };
      for (const rows of [[bad], [bad, row], [row, bad], [row, row]]) {
        expect(proposalFor(rows, "a")).toBeUndefined();
      }
    }
  });
});
