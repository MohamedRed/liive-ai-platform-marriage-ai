import { getFirestore } from "firebase-admin/firestore";
import { HttpsError, onCall, onRequest } from "firebase-functions/v2/https";
import { defineSecret, defineString } from "firebase-functions/params";
import Stripe from "stripe";
import { verifiedContact } from "../users/contact";
import { processEvent, signedEvent, startVerification } from "./sessions";

export { getIdentityStatus } from "./status";

const sandboxKey = defineSecret("STRIPE_IDENTITY_RESTRICTED_SANDBOX");
const signingSecret = defineSecret("STRIPE_IDENTITY_WEBHOOK_SANDBOX1");
const returnUrl = defineString("JM_IDENTITY_RETURN_URL");

function sandbox() {
  const key = sandboxKey.value();
  if (!key.startsWith("rk_test_")) throw new Error("Sandbox configuration required.");
  return new Stripe(key, { telemetry: false });
}

export const createIdentityVerificationSession = onCall({ secrets: [sandboxKey] }, async request => {
  const { auth, data } = request;
  if (!auth?.uid || !verifiedContact(auth.token)) {
    throw new HttpsError("unauthenticated", "Sign in with a verified account.");
  }
  if (!data || typeof data !== "object" || Array.isArray(data) || Object.keys(data).length) {
    throw new HttpsError("invalid-argument", "No identity parameters are accepted.");
  }
  try {
    return await startVerification(getFirestore(), sandbox().identity.verificationSessions, auth.uid, returnUrl.value());
  } catch (error) {
    if (error instanceof HttpsError) throw error;
    throw new HttpsError("unavailable", "Verification is unavailable.");
  }
});

export const stripeIdentityWebhook = onRequest(
  { secrets: [sandboxKey, signingSecret] },
  async (request, response) => {
    if (request.method !== "POST") {
      response.sendStatus(405);
      return;
    }
    try {
      const stripe = sandbox();
      const secret = signingSecret.value();
      if (!secret) throw new Error("Signing secret unavailable.");
      let event: Stripe.Event;
      try {
        event = signedEvent(stripe, request.rawBody, request.get("stripe-signature"), secret);
      } catch {
        response.sendStatus(400);
        return;
      }
      await processEvent(getFirestore(), stripe.identity.verificationSessions, event);
      response.sendStatus(200);
    } catch {
      // Stripe retries delivery. Do not log provider payloads, URLs or identity data.
      response.sendStatus(503);
    }
  },
);
