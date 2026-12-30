const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { initializeApp } = require("firebase-admin/app");
const { getFirestore, Timestamp } = require("firebase-admin/firestore");
const { initializeRegistration, profileChanges } = require("../lib/domains/users/registration");
const { getNetworkParticipation, saveParticipation } = require("../lib/domains/users/participation");
const { countSignup, issueCampaign, receiptFor } = require("../lib/domains/users/referrals");

const host = process.env.FIRESTORE_EMULATOR_HOST;
assert.match(host ?? "", /^127\.0\.0\.1:\d+$/, "Only use a local Firestore emulator");
const projectId = "demo-just-married";
const db = getFirestore(initializeApp({ projectId }));
const campaign = (id) => db.collection("REGISTRATION_CAMPAIGNS").doc(id);
const signups = async (link) => (await campaign(link.campaignId).get()).get("signups");

async function denied(path, method) {
  const url = "http://" + host + "/v1/projects/" + projectId + "/databases/(default)/documents/" + path;
  const response = await fetch(url, {
    method, body: method === "PATCH" ? JSON.stringify({ fields: {} }) : undefined,
    headers: { "Content-Type": "application/json" },
  });
  assert.equal(response.status, 403, method + " " + path);
}

async function verify() {
  const user = { uid: randomUUID(), email: "participant@example.invalid" };
  const account = db.collection("USER_INFO").doc(user.uid);
  const answers = db.collection("QAS").doc(user.uid);
  const changes = profileChanges({ displayName: "Test participant" });
  await Promise.all([
    initializeRegistration(db, user, changes), initializeRegistration(db, user),
  ]);
  await answers.update({ questions: { test: true } });
  await account.update({ blockedUserIds: ["blocked"] });
  await initializeRegistration(db, user);
  const before = await account.get();
  assert.equal(before.get("displayName"), changes.displayName);
  assert.deepEqual(before.get("blockedUserIds"), ["blocked"]);
  assert.deepEqual((await answers.get()).get("questions"), { test: true });
  assert.equal((await receiptFor(db, user.uid).get()).exists, false);

  const until = new Date(Date.now() + 60000);
  const a = await issueCampaign(db, "student-association", until);
  const b = await issueCampaign(db, "imam", until);
  const count = (uid, link, when = Date.now()) => countSignup(db, uid, when, {
    code: link.code, consent: true,
  });
  await Promise.all([count(user.uid, a), count(user.uid, a), count(user.uid, b)]);
  assert.equal((await signups(a)) + (await signups(b)), 1);
  assert.deepEqual((await receiptFor(db, user.uid).get()).data(), { counted: true });
  assert.deepEqual((await account.get()).data(), before.data());
  assert.deepEqual(Object.keys((await campaign(a.campaignId).get()).data()).sort(),
    ["channel", "enabled", "expiresAt", "signups"]);

  const queue = db.collection("MATCHING_REFRESH_QUEUE").doc(user.uid);
  assert.equal((await queue.get()).exists, false);
  for (const invalid of [
    { enabled: true }, { enabled: true, consentVersion: "old", expectedRevision: null },
    { enabled: true, consentVersion: "unified-network-v1" },
    { enabled: false, uid: "another" }, { enabled: false, campaign: "private" },
  ]) await assert.rejects(saveParticipation(db, user.uid, invalid), { code: "invalid-argument" });
  assert.equal((await queue.get()).exists, false);
  const read = (data = {}) => getNetworkParticipation.run({ auth: { uid: user.uid, token: {} }, data });
  await assert.rejects(read({ uid: user.uid }), { code: "invalid-argument" });
  assert.deepEqual(await read(), { enabled: false, revision: null });
  const optIn = { enabled: true, consentVersion: "unified-network-v1", expectedRevision: null };
  const optedIn = await saveParticipation(db, user.uid, optIn);
  assert.deepEqual(await read(), optedIn);
  const requestId = (await queue.get()).get("requestId");
  await saveParticipation(db, user.uid, optIn);
  assert.equal((await queue.get()).get("requestId"), requestId);
  await queue.update({ attemptId: "old", leaseUntil: Timestamp.fromDate(until) });
  const withdrawal = await saveParticipation(db, user.uid, { enabled: false });
  assert.notEqual(withdrawal.revision, optedIn.revision);
  assert.deepEqual(await read(), withdrawal);
  const afterWithdrawal = (await queue.get()).get("requestId");
  await assert.rejects(saveParticipation(db, user.uid, optIn), { code: "aborted" });
  await assert.rejects(saveParticipation(db, user.uid, { ...optIn, expectedRevision: optedIn.revision }),
    { code: "aborted" });
  assert.deepEqual(await saveParticipation(db, user.uid, { enabled: false }), withdrawal);
  assert.equal((await queue.get()).get("requestId"), afterWithdrawal);
  assert.notEqual((await queue.get()).get("requestId"), requestId);
  assert.equal((await queue.get()).get("attemptId"), null);
  assert.deepEqual((await account.get()).get("blockedUserIds"), ["blocked"]);
  assert.equal((await account.get()).get("matching.enabled"), false);

  const other = randomUUID();
  await count(other, { code: "e".repeat(48) });
  await count(other, a, Date.now() - 3600000);
  await campaign(a.campaignId).update({ enabled: false });
  await count(other, a);
  await campaign(b.campaignId).update({ expiresAt: Timestamp.fromMillis(0) });
  await count(other, b);
  assert.equal((await signups(a)) + (await signups(b)), 1);
  assert.equal((await receiptFor(db, other).get()).exists, false);
  for (const name of ["SANDBOX_SEARCHES", "SANDBOX_PAYMENT_RECEIPTS", "SANDBOX_OUTCOMES", "SANDBOX_FEEDBACK"]) {
    await denied(name + "/fixture", "GET");
    await denied(name + "/fixture", "PATCH");
  }
  for (const ref of [campaign(a.campaignId), receiptFor(db, user.uid)]) {
    await denied(ref.path, "GET");
    await denied(ref.path, "PATCH");
  }
  await require("./rules-emulator.cjs").checkRules(db);
  console.log("Registration race, retries, no profile mutation, expiry, revocation and rules passed.");
}

verify().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => db.terminate());
