import { readFileSync } from "node:fs";
import { join } from "node:path";
import { runInNewContext } from "node:vm";
import { withinHours } from "../domains/marriage/review-alerts";

describe("Stockholm delivery windows", () => {
  const weekdays = [{ days: [1, 2, 3, 4, 5], start: 9, end: 18 }];
  it("uses local calendar time across standard and daylight time", () => {
    expect(withinHours(weekdays, new Date("2026-01-12T07:59:59Z"))).toBe(false);
    expect(withinHours(weekdays, new Date("2026-01-12T08:00:00Z"))).toBe(true);
    expect(withinHours(weekdays, new Date("2026-07-13T07:00:00Z"))).toBe(true);
    expect(withinHours(weekdays, new Date("2026-07-13T16:00:00Z"))).toBe(false);
    expect(withinHours(weekdays, new Date("2026-07-12T12:00:00Z"))).toBe(false);
  });

  it("binds the overnight interval to the day it begins", () => {
    const saturday = [{ days: [6], start: 23, end: 3 }];
    const check = (when: string) => withinHours(saturday, new Date(when));
    expect(check("2026-10-24T21:00:00Z")).toBe(true);
    expect(check("2026-10-25T00:30:00Z")).toBe(true);
    expect(check("2026-10-25T01:30:00Z")).toBe(true);
    expect(check("2026-10-25T02:00:00Z")).toBe(false);
    expect(check("2026-10-26T00:00:00Z")).toBe(false);
  });

  it("denies malformed schedules", () => {
    expect(withinHours([], new Date())).toBe(true);
    expect(withinHours(null, new Date())).toBe(false);
    expect(withinHours([{ days: [], start: 1, end: 2 }], new Date())).toBe(false);
    expect(withinHours([{ days: [1, 1], start: 0, end: 24 }], new Date())).toBe(false);
  });
});

test("the push worker ignores private content and arbitrary actions", () => {
  const showNotification = jest.fn();
  const addEventListener = jest.fn();
  const path = join(__dirname, "../../../public/jm-alerts/worker.js");
  runInNewContext(readFileSync(path, "utf8"), { self: { addEventListener, registration: { showNotification } } });
  const [type, handler] = addEventListener.mock.calls[0];
  expect(type).toBe("push");
  const notification = { title: "private", body: "private" };
  handler({ data: { json: () => { throw Error(); } } });
  handler({ data: { json: () => ({ notification, data: { type: "other" } }) } });
  expect(showNotification).not.toHaveBeenCalled();
  handler({ data: { json: () => ({ notification, data: { type: "account_update" } }) }, waitUntil: jest.fn() });
  expect(showNotification).toHaveBeenCalledTimes(1);
  expect(JSON.stringify(showNotification.mock.calls)).not.toContain("private");
});
