import { Timestamp } from "firebase-admin/firestore";
import { reviewPending } from "../domains/marriage/review-notification";
import { currentPair } from "../domains/marriage/pair-evidence";

jest.mock("../domains/marriage/pair-evidence", () => ({
  currentPair: jest.fn(async () => ({
    revision: "current", a: { wali: "guardian" }, decision: { notify: ["member"], approvedBy: [] },
  })),
  mutual: jest.fn(() => true),
}));

describe("notification authorization against current owner settings", () => {
  const event = { userId: "member", matchedUserId: "other", waliId: "guardian", revision: "current" };
  const receipt = Timestamp.fromMillis(200);
  const settingsTime = Timestamp.fromMillis(100);
  const ref = { id: "outbox" };
  const where = jest.fn().mockReturnThis();
  const parent = { where, select: jest.fn().mockReturnThis(), limit: jest.fn().mockReturnThis() };
  const settings = { ref: { id: event.waliId, parent }, updateTime: settingsTime };

  async function check(currentTime?: Timestamp, owners = [event.waliId]) {
    const fields: Record<string, unknown> = {
      ...event, status: "pending", leaseUntil: Timestamp.fromMillis(Date.now() + 30000),
    };
    const doc = { updateTime: receipt, get: (key: string) => fields[key] };
    const tx = {
      getAll: jest.fn(async () => [doc, { updateTime: currentTime }]),
      get: jest.fn(async () => ({ size: owners.length, docs: owners.map(id => ({ id })) })),
    };
    const db = { runTransaction: (run: (tx: unknown) => Promise<boolean>) => run(tx) };
    const allowed = await reviewPending(db as any, ref as any, receipt, event, settings as any, "device");
    expect(tx.getAll).toHaveBeenCalledWith(ref, settings.ref);
    return allowed;
  }

  it("suppresses delivery if the device has disappeared, moved or has multiple owners", async () => {
    jest.clearAllMocks();
    for (const owners of [[], ["someone"], [event.waliId, "someone"]]) {
      expect(await check(settingsTime, owners)).toBe(false);
    }
    expect(where).toHaveBeenCalledWith("notification.fcmToken", "==", "device");
    expect(currentPair).not.toHaveBeenCalled();
  });

  it("drops an in-flight send when settings are deleted or changed after reading the device", async () => {
    jest.clearAllMocks();
    expect(await check()).toBe(false);
    expect(await check(new Timestamp(0, settingsTime.nanoseconds + 1000))).toBe(false);
    expect(currentPair).not.toHaveBeenCalled();
    expect(await check(settingsTime)).toBe(true);
    expect(currentPair).toHaveBeenCalledTimes(1);
  });
});
