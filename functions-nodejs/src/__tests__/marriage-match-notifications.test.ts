jest.mock("firebase-functions", () => ({
  logger: {
    error: jest.fn(),
    info: jest.fn(),
    warn: jest.fn(),
    debug: jest.fn(),
  },
}));

jest.mock("../domains/marriage/review-notification", () => ({
  claimNotification: jest.fn(async () => 'lease'),
  reviewPending: jest.fn(async () => true),
}));

import {
  deliverMatchAcceptanceNotification,
  MATCH_NOTIFICATION_MAX_ATTEMPTS,
} from "../domains/marriage/match-notifications";

describe("match acceptance notification delivery", () => {
  const baseEvent = {
    revision: "e".repeat(64),
    status: "pending",
    attempts: 0,
    userId: "user-1",
    matchedUserId: "match-1",
    waliId: "wali-1",
    type: "wali_match_acceptance_requested",
    payload: {
      userId: "user-1",
      matchedUserId: "match-1",
      waliId: "wali-1",
      notificationType: "match_acceptance_requested",
    },
  };

  const outboxSet = jest.fn();
  beforeEach(() => outboxSet.mockClear());

  function fakeDoc(data: Record<string, unknown>) {
    return {
      id: "outbox-1", ref: { update: outboxSet },
      data: () => data,
    };
  }

  const registered = {
    userId: "wali-1",
    notification: { fcmToken: "fcm-token", enabled: true, preferences: { enabled: true } },
  };
  function fakeDb(settingsData: Record<string, unknown> | null = registered) {
    const settingsSet = jest.fn().mockResolvedValue(undefined);
    return {
      outboxSet,
      settingsSet,
      collection: jest.fn((name: string) => ({
        doc: jest.fn((id?: string) => {
          if (name === "USER_SETTINGS") {
            expect(id).toBe("wali-1");
            return {
              get: jest.fn().mockResolvedValue({
                exists: Boolean(settingsData), ref: { update: settingsSet }, updateTime: "device",
                data: () => settingsData,
              }),
              set: settingsSet,
            };
          }
          return { set: outboxSet };
        }),
      })),
    };
  }

  it("sends wali FCM notifications and marks outbox records sent", async () => {
    const db = fakeDb();
    const messaging = { send: jest.fn().mockResolvedValue("message-1") };

    await expect(deliverMatchAcceptanceNotification(db as any, messaging as any, fakeDoc(baseEvent) as any)).resolves.toBe("sent");

    expect(messaging.send).toHaveBeenCalledWith(expect.objectContaining({
      token: "fcm-token",
      notification: expect.objectContaining({
        title: "Just Married",
      }),
      data: { type: "account_update" },
    }));
    expect(JSON.stringify(messaging.send.mock.calls)).not.toContain("user-1");
    expect(db.outboxSet).toHaveBeenCalledWith(expect.objectContaining({
      status: "sent",
      fcmMessageId: "message-1",
    }), { lastUpdateTime: "lease" });
  });

  it.each([
    { ...registered, notification: { ...registered.notification, fcmToken: " device " } },
    { ...registered, notification: { ...registered.notification, fcmToken: "two devices" } },
    { ...registered, userId: "other" },
    { notification: registered.notification },
    { ...registered, notification: { ...registered.notification, enabled: false } },
    { ...registered, notification: { ...registered.notification, preferences: {} } },
    { ...registered, notification: { ...registered.notification, preferences: { enabled: false } } },
    { ...registered, notification: { ...registered.notification, preferences: { enabled: true, matchAccepted: false } } },
    { ...registered, notification: { ...registered.notification, preferences: { enabled: "true" } } },
  ])("suppresses review notifications without current owner and enabled preferences", async settings => {
    const messaging = { send: jest.fn() };
    const db = fakeDb(settings);
    await expect(deliverMatchAcceptanceNotification(db as any, messaging as any, fakeDoc(baseEvent) as any))
      .resolves.toBe("skipped");
    expect(messaging.send).not.toHaveBeenCalled();
  });

  it("skips delivery when the wali has no FCM token", async () => {
    const db = fakeDb({ ...registered, notification: { ...registered.notification, fcmToken: null } });
    const messaging = { send: jest.fn() };

    await expect(deliverMatchAcceptanceNotification(db as any, messaging as any, fakeDoc(baseEvent) as any)).resolves.toBe("skipped");

    expect(messaging.send).not.toHaveBeenCalled();
    expect(db.outboxSet).toHaveBeenCalledWith(expect.objectContaining({
      status: "skipped",
      lastError: "Notification device unavailable",
    }), { lastUpdateTime: "lease" });
  });

  it.each([
    { revision: "" }, { revision: "late" }, { attempts: -1 }, { attempts: 0.1 }, { attempts: "3" },
    { waliId: "wali/path/other" }, { waliId: " wali-1" }, { matchedUserId: "user-1" },
  ])("quarantines malformed events before looking up any device", async patch => {
    const db = fakeDb();
    const messaging = { send: jest.fn() };
    await expect(deliverMatchAcceptanceNotification(db as any, messaging as any,
      fakeDoc({ ...baseEvent, ...patch }) as any)).resolves.toBe("dead_letter");
    expect(db.collection).not.toHaveBeenCalled();
    expect(messaging.send).not.toHaveBeenCalled();
  });

  it("dead-letters poison notifications after bounded attempts", async () => {
    const db = fakeDb();
    const messaging = { send: jest.fn() };

    await expect(deliverMatchAcceptanceNotification(
      db as any,
      messaging as any,
      fakeDoc({ ...baseEvent, attempts: MATCH_NOTIFICATION_MAX_ATTEMPTS }) as any,
    )).resolves.toBe("dead_letter");

    expect(messaging.send).not.toHaveBeenCalled();
    expect(db.outboxSet).toHaveBeenCalledWith(expect.objectContaining({
      status: "dead_letter",
      lastError: "Maximum match notification delivery attempts exceeded",
    }), { lastUpdateTime: "lease" });
  });

  it("clears permanently invalid wali FCM tokens instead of retrying forever", async () => {
    const db = fakeDb();
    const permanentError = Object.assign(new Error("Requested entity was not found."), {
      code: "messaging/registration-token-not-registered",
    });
    const messaging = { send: jest.fn().mockRejectedValue(permanentError) };

    await expect(deliverMatchAcceptanceNotification(db as any, messaging as any, fakeDoc(baseEvent) as any)).resolves.toBe("skipped");

    expect(db.settingsSet).toHaveBeenCalledWith(expect.objectContaining({
      "notification.fcmToken": expect.anything(),
      "notification.fcmTokenInvalidatedAt": expect.anything(),
    }), { lastUpdateTime: "device" });
    expect(db.outboxSet).toHaveBeenCalledWith(expect.objectContaining({
      status: "skipped",
      lastError: "Wali FCM token is permanently invalid",
    }), { lastUpdateTime: "lease" });
  });

  it("marks transient delivery failures for retry", async () => {
    const db = fakeDb();
    const messaging = { send: jest.fn().mockRejectedValue(new Error("FCM unavailable")) };

    await expect(deliverMatchAcceptanceNotification(db as any, messaging as any, fakeDoc(baseEvent) as any)).resolves.toBe("failed");

    expect(db.outboxSet).toHaveBeenCalledWith(expect.objectContaining({
      status: "delivery_failed",
      lastError: "Delivery failed",
    }), { lastUpdateTime: "lease" });
  });
});
