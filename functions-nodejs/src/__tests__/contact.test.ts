import { verifiedContact, initializePhoneAccount } from "../domains/users/contact";

describe("verified contact", () => {
  const phone = { firebase: { sign_in_provider: "phone" }, phone_number: "+12025550123" };

  test("requires the session provider to establish the phone claim", () => {
    expect(verifiedContact(phone)).toBe(true);
    expect(verifiedContact({ email_verified: true })).toBe(true);
    for (const item of [undefined, {}, { ...phone, firebase: { sign_in_provider: "password" } },
      { ...phone, firebase: { sign_in_provider: "anonymous" }, email_verified: true },
      { ...phone, phone_number: "invalid" }, { ...phone, phone_number: 123 }]) {
      expect(verifiedContact(item)).toBe(false);
    }
  });

  test("a client cannot supply a phone number or select an account", async () => {
    const call = (token: unknown, data: unknown) => initializePhoneAccount.run({
      auth: { uid: "synthetic", token }, data,
    } as any);
    await expect(call({}, phone)).rejects.toMatchObject({ code: "unauthenticated" });
    await expect(call(phone, { uid: "another" })).rejects.toMatchObject({ code: "invalid-argument" });
    await expect(call(phone, { phone_number: phone.phone_number })).rejects.toMatchObject({ code: "invalid-argument" });
  });
});
