import { HttpsError } from "firebase-functions/v2/https";
import { QuestionLayer } from "@livve-1/database-types";
import { verifiedContact } from "../users/contact";

interface CallableAuthLike {
  uid?: unknown;
  token?: Parameters<typeof verifiedContact>[0];
}

export function requireAuthenticatedUid(auth: CallableAuthLike | null | undefined): string {
  if (!auth || auth.token?.firebase?.sign_in_provider === "anonymous" || typeof auth.uid !== "string" || !auth.uid.trim()) {
    throw new HttpsError("unauthenticated", "You must be logged in to use Marriage AI.");
  }
  return auth.uid.trim();
}

export function requireVerifiedUid(auth: CallableAuthLike | null | undefined): string {
  const uid = requireAuthenticatedUid(auth);
  if (!verifiedContact(auth?.token)) {
    throw new HttpsError("permission-denied", "Sign in with a verified account.");
  }
  return uid;
}

export function isQuestionLayer(value: unknown): value is QuestionLayer {
  return Object.values(QuestionLayer)
    .filter((layerValue) => typeof layerValue === "number")
    .includes(value as QuestionLayer);
}
