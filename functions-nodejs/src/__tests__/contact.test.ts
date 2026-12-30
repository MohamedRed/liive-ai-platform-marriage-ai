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

  test("does not coerce malformed email flags, provider records or phone numbers", () => {
    for (const token of [
      { email_verified: "true" }, { email_verified: 1 }, { email_verified: true, firebase: null },
      { email_verified: true, firebase: [] }, { phone_number: phone.phone_number },
    ]) {
      expect(verifiedContact(token as any)).toBe(false);
    }
    for (const phone_number of ["12025550123", "+00000000", "+1234567", "+1234567890123456", "+1٢٣٤٥٦٧٨", "+12025550123\n"]) {
      expect(verifiedContact({ ...phone, phone_number })).toBe(false);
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
