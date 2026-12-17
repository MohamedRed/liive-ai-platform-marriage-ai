import { adaptiveRefreshEnabled } from "../domains/marriage/matching-events";

describe("adaptive refresh deployment default", () => {
  const original = process.env.ADAPTIVE_REFRESH_LIVE;

  afterEach(() => {
    if (original === undefined) {
      delete process.env.ADAPTIVE_REFRESH_LIVE;
    } else {
      process.env.ADAPTIVE_REFRESH_LIVE = original;
    }
  });

  it("enables durable refresh recovery when no override is supplied", () => {
    delete process.env.ADAPTIVE_REFRESH_LIVE;
    expect(adaptiveRefreshEnabled()).toBe(true);
    expect(adaptiveRefreshEnabled("")).toBe(true);
    expect(adaptiveRefreshEnabled("true")).toBe(true);
  });

  it("requires explicit false to select legacy mode", () => {
    process.env.ADAPTIVE_REFRESH_LIVE = "false";
    expect(adaptiveRefreshEnabled()).toBe(false);
    expect(adaptiveRefreshEnabled("false")).toBe(false);
  });

  it("rejects invalid settings rather than silently disabling recovery", () => {
    expect(() => adaptiveRefreshEnabled("tru")).toThrow("ADAPTIVE_REFRESH_LIVE");
  });
});
