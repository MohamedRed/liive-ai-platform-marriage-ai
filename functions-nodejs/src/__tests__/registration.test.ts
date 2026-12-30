import { parseAttribution, recordReferral, issueCampaign } from "../domains/users/referrals";
import { getPartnerPreferences, setPartnerPreferences } from "../domains/users/partner-preferences";
import { getNetworkParticipation, setNetworkParticipation } from "../domains/users/participation";
import { profileChanges } from "../domains/users/registration";

const code = "b".repeat(48);

describe("participant registration", () => {
  it("accepts only an opaque campaign and explicit opt-in", () => {
    expect(parseAttribution({ code, consent: true })).toEqual({ code, consent: true });
    for (const data of [
      null, {}, { code }, { code, consent: false }, { code, consent: "true" },
      { code, consent: true, uid: "target" }, { code, consent: true, group: "school" },
      { code: "school", consent: true }, { code: code + "/", consent: true },
    ]) expect(() => parseAttribution(data)).toThrow("Invalid referral consent");
  });

  it("rejects anonymous and unauthenticated calls before DB access", async () => {
    for (const auth of [undefined, { uid: "one", token: { firebase: { sign_in_provider: "anonymous" } } }]) {
      for (const handler of [getPartnerPreferences, setPartnerPreferences]) {
        await expect(handler.run({ auth, data: {} } as any)).rejects.toHaveProperty("code", "unauthenticated");
      }
      await expect(getNetworkParticipation.run({ auth, data: {} } as any))
        .rejects.toHaveProperty("code", "unauthenticated");
      await expect(setNetworkParticipation.run({ auth, data: { enabled: false } } as any))
        .rejects.toHaveProperty("code", "unauthenticated");
      await expect(recordReferral.run({ auth, data: { code, consent: true } } as any))
        .rejects.toHaveProperty("code", "unauthenticated");
    }
  });

  it("requires an approved channel and future campaign expiry", async () => {
    await expect(issueCampaign({} as any, "secret-school-name", new Date(Date.now() + 60000))).rejects.toThrow();
    await expect(issueCampaign({} as any, "mosque", new Date(0))).rejects.toThrow("future expiry");
  });

  it("keeps registration sources, roles and safety fields off participant edits", () => {
    expect(profileChanges({ name: { firstName: " A ", lastName: "B" } }))
      .toEqual({ name: { firstName: "A", lastName: "B" } });
    for (const invalid of [
      {}, { role: "admin" }, { userId: "other" }, { verified: true },
      { "matching.enabled": true }, { matching: { enabled: true } }, { communityId: "school" }, { campaign: code }, { blockedUserIds: [] },
      { "userMetadata.isDeleted": false }, { userMetadata: { isHidden: false } },
      { name: { firstName: "A", lastName: "B", source: "mosque" } },
    ]) expect(() => profileChanges(invalid)).toThrow("Invalid profile fields");
  });
});
