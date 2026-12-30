import { unavailableForMatching } from "../domains/marriage/profile-visibility";

const cases: [Record<string, unknown>, boolean][] = require("./visibility-cases.json");

test.each(cases)("respects every visibility field in %j", (row, expected) => {
  const get = (key: string) => key.split(".").reduce<unknown>(
    (parent, field) => (parent as Record<string, unknown> | undefined)?.[field], row);
  expect(!unavailableForMatching({ get })).toBe(expected);
});
