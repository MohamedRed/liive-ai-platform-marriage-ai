import { adaptiveRefreshEnabled, buildMatchingEventPayload, routingPayload } from "../domains/marriage/matching-events";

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

  it.each(["true", "false"])("redacts initial events and old outbox retries in mode %s", mode => {
    process.env.ADAPTIVE_REFRESH_LIVE = mode;
    const event = buildMatchingEventPayload({ userID: "one", questionId: "q1", layer: 3 });
    expect(event.triggering_qa).toEqual({ qa_id: "q1", layer: 3 });
    const old = { ...event, answer: "private", triggering_qa: {
      ...event.triggering_qa, question: "private", answer: "private", section: "private",
    } };
    expect(routingPayload(old)).toEqual(event);
    expect(() => routingPayload({ ...old, triggering_qa: { ...old.triggering_qa, layer: "private" as any } }))
      .toThrow();
  });

  it("rejects invalid settings rather than silently disabling recovery", () => {
    expect(() => adaptiveRefreshEnabled("tru")).toThrow("ADAPTIVE_REFRESH_LIVE");
  });
});
