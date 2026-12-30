import { createHash } from "node:crypto";
import type { Firestore } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import type Stripe from "stripe";
import { assertSession, decision, hostedUrl, policy, Role, Session } from "./evidence";
import { isBound, currentAdult, expiresAt } from "./freshness";
import { ownerFor, persist, proofFor, subject } from "./store";

type Sessions = Pick<Stripe.Identity.VerificationSessionsResource, "create" | "retrieve">;

function returnAddress(value: string) {
  const url = new URL(value);
  if (url.protocol !== "https:" || url.username || url.password || url.search || url.hash ||
      !url.pathname.endsWith("/dashboard/onboarding")) {
    throw new Error("Invalid identity return URL.");
  }
  return url.href;
}

async function currentSession(api: Sessions, id: string, uid: string) {
  const session = await api.retrieve(id, { expand: ["verified_outputs.dob"] });
  assertSession(session, uid, id);
  return session;
}

export async function startVerification(db: Firestore, api: Sessions, uid: string, returnUrl: string) {
  const [role, current] = await Promise.all([subject(db, uid), proofFor(db, uid).get()]);
  if (isBound(current, role)) {
    const status = current.get("status");
    if (status === "processing") return { status };
    if (currentAdult(current, role)) {
      // Repair only the displayed status fields, without extending or rewriting the proof.
      const projection = db.collection("IDENTITY_STATUS").doc(uid);
      await db.runTransaction(async tx => {
        const [proof, view] = await tx.getAll(current.ref, projection);
        if (!currentAdult(proof, role) || !proof.updateTime!.isEqual(current.updateTime!) ||
            await subject(db, uid, tx) !== role) {
          throw new HttpsError("aborted", "Verification changed.");
        }
        const validUntil = expiresAt(proof.get("ageProof.checkedAt").toDate());
        if (view.get("validUntil") !== validUntil || view.get("role") !== role ||
            view.get("status") !== status || Object.keys(view.data() ?? {}).length !== 3) {
          tx.set(projection, { status, role, validUntil });
        }
      });
      return { status };
    }
    if (status === "requires_input") {
      const session = await currentSession(api, current.get("sessionId"), uid);
      const result = decision(session, new Date());
      await persist(db, current, role, session.id, result, "resume");
      return result.status === "requires_input"
        ? { status: result.status, url: hostedUrl(session.url) } : { status: result.status };
    }
  }

  // Concurrent attempts for one account revision share a Stripe request.
  const revision = current.updateTime;
  const idempotencyKey = createHash("sha256").update(JSON.stringify([
    policy, uid, role, revision?.seconds, revision?.nanoseconds,
  ])).digest("hex");
  const session = await api.create({
    type: "document", client_reference_id: uid, return_url: returnAddress(returnUrl),
    options: { document: {
      require_id_number: true, require_live_capture: true, require_matching_selfie: true,
    } },
  }, { idempotencyKey });
  assertSession(session, uid, session.id);
  if (session.status !== "requires_input" || session.redaction) throw new Error("Unexpected initial state.");
  const url = hostedUrl(session.url);
  await persist(db, current, role, session.id, { status: session.status }, "create");
  return { status: session.status, url };
}

export function signedEvent(
  stripe: Stripe, body: Buffer, signature: string | undefined, webhookSecret: string,
) {
  if (!signature || !webhookSecret) throw new HttpsError("invalid-argument", "Missing signature.");
  const event = stripe.webhooks.constructEvent(body, signature, webhookSecret);
  if (event.livemode !== false) throw new Error("Wrong Stripe environment.");
  return event;
}

export async function processEvent(db: Firestore, api: Sessions, event: Stripe.Event) {
  if (event.livemode !== false || !event.type.startsWith("identity.verification_session.")) return;
  const incoming = event.data.object as Session;
  if (incoming.object !== "identity.verification_session" || incoming.livemode !== false ||
      !/^vs_[a-zA-Z0-9]+$/.test(incoming.id)) throw new Error("Invalid session event.");
  const owner = await ownerFor(db, incoming.id).get();
  // Only sessions created by this service are actionable. A redacted event
  // may no longer contain client_reference_id, so route by the bound ID.
  if (!owner.exists) return;
  const uid: string = owner.get("uid");
  const role: Role = owner.get("role");
  const current = await proofFor(db, uid).get();
  if (!isBound(current, role) || current.get("sessionId") !== incoming.id ||
      current.get("status") === "redacted") return;
  if (event.type === "identity.verification_session.redacted" || incoming.redaction) {
    await persist(db, current, role, incoming.id, { status: "redacted" }, "event");
    return;
  }
  // Delivery order and the event payload are not evidence of the current
  // outcome. Only the authenticated retrieval supplies verified birth data.
  const session = await currentSession(api, incoming.id, uid);
  await persist(db, current, role, incoming.id, decision(session, new Date()), "event");
}
