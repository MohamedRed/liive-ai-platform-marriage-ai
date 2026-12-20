import { HttpsError } from "firebase-functions/v2/https";
import { QuestionLayer } from "@livve-1/database-types";

interface CallableAuthLike {
  uid?: unknown;
}

export function requireAuthenticatedUid(auth: CallableAuthLike | null | undefined): string {
  if (!auth || typeof auth.uid !== "string" || !auth.uid.trim()) {
    throw new HttpsError("unauthenticated", "You must be logged in to use Marriage AI.");
  }
  return auth.uid.trim();
}

export function isQuestionLayer(value: unknown): value is QuestionLayer {
  return Object.values(QuestionLayer)
    .filter((layerValue) => typeof layerValue === "number")
    .includes(value as QuestionLayer);
}
