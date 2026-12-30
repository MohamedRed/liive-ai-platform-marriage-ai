import type Stripe from "stripe";

export type Session = Stripe.Identity.VerificationSession;
export type Role = "userId" | "waliId";
export const policy = "stripe-document-v1";
export const environment = "sandbox";

type BirthDate = Stripe.Identity.VerificationSession.VerifiedOutputs.Dob;

export function ageAtVerification(dob: BirthDate | null | undefined, now: Date) {
  if (!dob) return null;
  const { year, month, day } = dob;
  if (typeof year !== "number" || typeof month !== "number" || typeof day !== "number") return null;
  const birth = new Date(Date.UTC(year, month - 1, day));
  if (birth.getUTCFullYear() !== year || birth.getUTCMonth() + 1 !== month ||
      birth.getUTCDate() !== day || birth > now) return null;
  const beforeBirthday = now.getUTCMonth() + 1 < month ||
    (now.getUTCMonth() + 1 === month && now.getUTCDate() < day);
  const years = now.getUTCFullYear() - year - Number(beforeBirthday);
  return years >= 0 && years < 120 ? years : null;
}

export function assertSession(session: Session, uid: string, sessionId: string) {
  if (!/^vs_[a-zA-Z0-9]+$/.test(sessionId) || session.id !== sessionId ||
      session.livemode !== false || session.client_reference_id !== uid ||
      session.type !== "document") {
    throw new Error("Invalid verification session.");
  }
}

export function decision(session: Session, now: Date) {
  if (session.redaction) return { status: "redacted" } as const;
  if (session.status !== "verified") return { status: session.status };
  const years = ageAtVerification(session.verified_outputs?.dob, now);
  if (years === null) return { status: "incomplete" } as const;
  if (years < 18) return { status: "underage" } as const;
  return {
    status: "verified",
    ageProof: { sessionId: session.id, years, checkedAt: now },
  } as const;
}

export function hostedUrl(url: string | null) {
  if (!url) throw new Error("Missing verification link.");
  const link = new URL(url);
  if (link.origin !== "https://verify.stripe.com" || link.username || link.password) {
    throw new Error("Invalid verification link.");
  }
  return link.href;
}
