import { verifiedContact } from "../users/contact";
import { randomUUID } from "node:crypto";
import { getFirestore, Timestamp, Transaction, Firestore } from "firebase-admin/firestore";
import { z } from "zod";
import { defineSecret } from "firebase-functions/params";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { currentAdult } from "../identity-verification/freshness";
import { proofFor, subject } from "../identity-verification/store";
import { requireAuthenticatedUid } from "./request-validation";

const launch = z.object({ language: z.enum(["en", "fr", "ar", "sv"]) }).strict();
const key = defineSecret("LIVEKIT_API_KEY");
const secret = defineSecret("LIVEKIT_API_SECRET");
const websocket = defineSecret("LIVEKIT_WEBSOCKET_URL");
export const sessionFor = (db: Firestore, uid: string) => db.collection("VOICE_INTERVIEWS").doc(uid);

export async function verifiedParticipant(tx: Transaction, db: Firestore, uid: string) {
  const record = await tx.get(proofFor(db, uid));
  if (!currentAdult(record, "userId") || await subject(db, uid, tx) !== "userId") {
    throw new HttpsError("permission-denied", "A verified adult participant is required.");
  }
  return record.get("sessionId") as string;
}

export async function requireInterview(
  tx: Transaction, db: Firestore, uid: string, identitySession: string, sessionId: string,
) {
  const session = await tx.get(sessionFor(db, uid));
  const expiry = session.get("expiresAt");
  if (session.get("sessionId") !== sessionId || session.get("identitySession") !== identitySession ||
      !(expiry instanceof Timestamp) || expiry.toMillis() <= Date.now()) {
    throw new HttpsError("failed-precondition", "Interview expired.");
  }
}

export async function createInterview(db: Firestore, uid: string, config: {
  apiKey: string; apiSecret: string; url: string; language: z.infer<typeof launch>["language"];
}) {
  const { AccessToken, RoomAgentDispatch, RoomConfiguration, TrackSource } = await import("livekit-server-sdk");
  if (!config.apiKey || !config.apiSecret || new URL(config.url).protocol !== "wss:") {
    throw new HttpsError("failed-precondition", "Interview service unavailable.");
  }
  const room = "jm-interview-" + randomUUID();
  // Only the participant receives this capability. It never enters room metadata or an agent tool.
  const sessionId = randomUUID();
  const token = new AccessToken(config.apiKey, config.apiSecret, { identity: uid, ttl: 300 });
  token.addGrant({
    room, roomJoin: true, canSubscribe: true, canPublish: true, canPublishData: true,
    canPublishSources: [TrackSource.MICROPHONE], canUpdateOwnMetadata: false,
  });
  // The SDK's JSON conversion emits every protobuf default, including
  // dispatch options older servers reject. Send only deliberately set fields.
  class InterviewRoomConfig extends RoomConfiguration {
    protected override toJSON() { return this.toJson({ emitDefaultValues: false }); }
  }
  token.roomConfig = new InterviewRoomConfig({
    maxParticipants: 2, emptyTimeout: 60,
    agents: [new RoomAgentDispatch({ agentName: "just-married-interview", metadata: JSON.stringify({ uid, room, language: config.language }) })],
  });
  const accessToken = await token.toJwt();
  await db.runTransaction(async tx => {
    const identitySession = await verifiedParticipant(tx, db, uid);
    tx.set(sessionFor(db, uid), {
      sessionId, identitySession, expiresAt: Timestamp.fromMillis(Date.now() + 60 * 60 * 1000),
    });
  });
  return { accessToken, room, sessionId, url: config.url };
}

export const checkInterviewIdentity = onCall(async ({ auth, data }) => {
  const uid = requireAuthenticatedUid(auth);
  if (!verifiedContact(auth?.token)) {
    throw new HttpsError("permission-denied", "Sign in with a verified account.");
  }
  const input = z.object({ sessionId: z.string().uuid() }).strict().safeParse(data);
  if (!input.success) throw new HttpsError("invalid-argument", "An interview session is required.");
  const db = getFirestore();
  return db.runTransaction(async tx => {
    const proof = await verifiedParticipant(tx, db, uid);
    await requireInterview(tx, db, uid, proof, input.data.sessionId);
    const view = await tx.get(db.collection("IDENTITY_STATUS").doc(uid));
    const until = view.get("validUntil");
    return { verified: view.get("role") === "userId" && view.get("status") === "verified" &&
      Number.isSafeInteger(until) && until > Date.now() };
  }, { readOnly: true });
});

export const startVoiceInterview = onCall({ secrets: [key, secret, websocket] }, async request => {
  const uid = requireAuthenticatedUid(request.auth);
  if (!verifiedContact(request.auth?.token)) {
    throw new HttpsError("permission-denied", "Sign in with a verified account.");
  }
  const input = launch.safeParse(request.data);
  if (!input.success) throw new HttpsError("invalid-argument", "Choose an interview language.");
  return createInterview(getFirestore(), uid, {
    language: input.data.language,
    apiKey: key.value(), apiSecret: secret.value(), url: websocket.value(),
  });
});
