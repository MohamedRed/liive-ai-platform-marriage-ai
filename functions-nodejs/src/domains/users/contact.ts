import { getAuth } from "firebase-admin/auth";
import { getFirestore } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { initializeRegistration } from "./registration";

type Claims = { firebase?: { sign_in_provider?: string }; phone_number?: unknown; email_verified?: unknown };

function phoneSession(token?: Claims) {
  return token?.firebase?.sign_in_provider === "phone" &&
    typeof token.phone_number === "string" && /^\+[1-9]\d{7,14}$/.test(token.phone_number);
}

export function verifiedContact(token?: Claims) {
  const firebase = token?.firebase;
  if (firebase !== undefined && (!firebase || typeof firebase !== "object" || Array.isArray(firebase))) return false;
  return firebase?.sign_in_provider !== "anonymous" &&
    (token?.email_verified === true || phoneSession(token));
}

// A new phone session may arrive before the asynchronous Auth creation trigger.
export const initializePhoneAccount = onCall(async ({ auth, data }) => {
  if (!auth?.uid || !phoneSession(auth.token)) {
    throw new HttpsError("unauthenticated", "A verified phone session is required.");
  }
  if (!data || typeof data !== "object" || Array.isArray(data) || Object.keys(data).length) {
    throw new HttpsError("invalid-argument", "No account selector is allowed.");
  }
  const user = await getAuth().getUser(auth.uid);
  if (user.disabled || user.phoneNumber !== auth.token.phone_number) {
    throw new HttpsError("permission-denied", "Account unavailable.");
  }
  await initializeRegistration(getFirestore(), user);
  return { success: true };
});
