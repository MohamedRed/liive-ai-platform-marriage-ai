const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");

async function createSession(anonymous = false) {
  const signup = await fetch("http://127.0.0.1:9198/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      returnSecureToken: true,
      ...(!anonymous && { email: randomUUID() + "@example.invalid", password: randomUUID() }),
    }),
  });
  assert.equal(signup.status, 200);
  const { localId: uid, idToken } = await signup.json();
  assert.ok(uid && idToken);
  const endpoint = "http://127.0.0.1:8876/v1/projects/demo-just-married/databases/(default)/documents/";
  async function expect(path, status, method = "GET") {
    const response = await fetch(endpoint + path, {
      method,
      headers: { authorization: "Bearer " + idToken, "content-type": "application/json" },
      body: method === "PATCH" ? JSON.stringify({ fields: {} }) : undefined,
    });
    await response.body?.cancel();
    assert.equal(response.status, status, method + " " + path.split("/")[0]);
  }
  return { uid, expect };
}

async function checkRules(db) {
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, "127.0.0.1:8876");
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, "127.0.0.1:9198");
  assert.equal(db.projectId, "demo-just-married");
  const owner = await createSession();
  const other = await createSession();
  const anonymous = await createSession(true);
  const { uid } = owner;
  const profile = db.doc("USER_INFO/" + uid);
  const version = db.doc("ANSWER_REVISIONS/" + uid);
  const status = db.doc("IDENTITY_STATUS/" + uid);
  const privateRows = [
    "QAS", "USER_SETTINGS", "NEXT_QUESTION_SUGGESTIONS", "REGISTRATION_CAMPAIGNS", "REGISTRATION_RECEIPTS",
    "ID_SESSION_OWNERS", "ID_VERIFICATIONS", "VOICE_INTERVIEWS", "QA_EDIT_LOGS", "WALI_INFO",
    "USER_WALI_RELATION_VERIFICATIONS", "WALI_INVITATIONS", "MATCH_DECISIONS", "MATCH_EXCLUSIONS",
    "MATCHES", "MATCHING_EVENT_OUTBOX", "MATCHING_REFRESH_QUEUE", "MATCHING_REFRESH_EVIDENCE",
    "MATCHING_REFRESH_VECTOR_LEDGER", "MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX", "SUPERVISED_CHATS",
    "USER_SAFETY_BLOCKS", "USER_SAFETY_REPORTS", "SANDBOX_FEEDBACK", "SANDBOX_PAYMENT_RECEIPTS",
    "SANDBOX_OUTCOMES", "SANDBOX_SEARCHES",
  ].map(name => db.doc(name + "/" + uid));
  const nested = db.doc("MATCHING_REFRESH_EVIDENCE/" + uid + "/generations/example");
  const anonymousProfile = db.doc("USER_INFO/" + anonymous.uid);
  const owned = [profile, version, status];
  const seeded = [...owned, ...privateRows, nested, anonymousProfile];
  try {
    await owner.expect(profile.path, 404);
    await status.set({ status: "start", role: "userId" });
    await owner.expect(status.path, 403);
    await anonymousProfile.set({ userId: anonymous.uid });
    await anonymous.expect(anonymousProfile.path, 403);
    await profile.set({ userId: uid });
    await owner.expect(version.path, 404);
    await version.set({ updatedAt: new Date() });
    for (const ref of owned) {
      await owner.expect(ref.path, 200);
      await owner.expect(ref.parent.path, 403);
      await other.expect(ref.path, 403);
      for (const method of ["PATCH", "DELETE"]) await owner.expect(ref.path, 403, method);
    }
    await status.delete();
    await owner.expect(status.path, 404);
    for (const role of ["userId", "waliId"]) {
      for (const state of ["start", "requires_input", "processing", "redacted", "incomplete", "canceled", "underage"]) {
        await status.set({ role, status: state });
        await owner.expect(status.path, 200);
      }
      // A legacy verification without an expiry is shown as expired by the client.
      await status.set({ role, status: "verified" });
      await owner.expect(status.path, 200);
      await status.update({ validUntil: Date.now() });
      await owner.expect(status.path, 200);
      for (const fields of [
        { sessionId: "private" }, { ageProof: { years: 31 } }, { status: "other" },
        { role: "other" }, { validUntil: "private" }, { validUntil: -1 }, { validUntil: 5.5 },
        { validUntil: { private: true } }, { status: "processing" },
      ]) {
        await status.set({ role, status: "verified", validUntil: Date.now(), ...fields });
        await owner.expect(status.path, 403);
      }
    }
    await status.set({ status: "start", role: "userId" });
    await version.update({ answer: "must never be visible" });
    await owner.expect(version.path, 403);
    await version.set({ updatedAt: new Date() });
    const batch = db.batch();
    for (const ref of [...privateRows, nested]) batch.set(ref, { userId: uid });
    await batch.commit();
    for (const ref of [...privateRows, nested]) {
      await owner.expect(ref.path, 403);
      await owner.expect(ref.path, 403, "PATCH");
    }
    for (const data of [{ userId: other.uid }, { userId: uid, userMetadata: { isDeleted: true } }]) {
      await profile.set(data);
      for (const ref of owned) await owner.expect(ref.path, 403);
    }
  } finally {
    const cleanup = db.batch();
    for (const ref of seeded) cleanup.delete(ref);
    await cleanup.commit();
  }
  console.log("Owner, cross-account, anonymous, missing profile, raw evidence and revoked session rules passed.");
}

module.exports = { checkRules };
