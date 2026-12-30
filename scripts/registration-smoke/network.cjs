const assert = require('node:assert/strict');
const { raceRequests } = require('./concurrent.cjs');
const { introductions, overview, invoke } = require('./introductions.cjs');
const { randomUUID } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { createRequire } = require('node:module');
const { join } = require('node:path');
const backend = createRequire(join(__dirname, '../../functions-nodejs/package.json'));
const { connectWali } = require('./wali.cjs');
const { initializeRegistration } = backend('./lib/domains/users/registration');
const { recordReferral, getPartnerPreferences, setPartnerPreferences, setNetworkParticipation } = backend('./lib/domains/users');

const caller = (uid) => ({ uid, token: { firebase: { sign_in_provider: 'password' } } });

async function seedParticipant(db, auth, provider, gender, lookingFor) {
  const uid = randomUUID();
  const user = await auth.createUser({
    uid, email: uid + '@example.invalid', emailVerified: true, password: randomUUID(),
  });
  await initializeRegistration(db, user);

  // Reported age deliberately disagrees with both external outcomes.
  const wali = randomUUID();
  await initializeRegistration(db, await auth.createUser({ uid: wali }));
  await db.doc('USER_INFO/' + uid).update({ age: 26, gender, lookingFor: [lookingFor] });
  const preferences = {
    requestId: randomUUID(), expectedRevision: null, ageRange: { min: 27, max: 29 },
    geography: { home: gender === 'male' ? 'stockholm' : 'uppsala', maxDistanceKm: 64,
      relocateTo: [], acceptIncoming: false },
  };
  const read = data => getPartnerPreferences.run({ auth: caller(uid), data });
  assert.deepEqual(await read({}), { preferences: null });
  await assert.rejects(read({ uid: wali }), { code: 'invalid-argument' });
  await setPartnerPreferences.run({ auth: caller(uid), data: preferences });
  assert.deepEqual(await read({}), { preferences: { revision: preferences.requestId,
    ageRange: preferences.ageRange, geography: preferences.geography } });
  const [first, second] = await raceRequests('Verification start', [provider.start(uid), provider.start(uid)]);
  assert.equal(first.url, second.url);
  assert.equal((await provider.start(uid)).url, first.url);
  return { uid, wali };
}

function networkProbe(direct, invited) {
  return (state, other = invited, revision = '') => execFileSync('python3', [join(__dirname, 'network.py'), state, direct, other, revision], {
    stdio: 'inherit', env: { ...process.env, JM_IDENTITY_ENVIRONMENT: 'sandbox', PYTHONPATH: process.cwd() },
  });
}

// Even a ranking with current version stamps must not override a private limit.
async function incompatibleRows(db, left, right) {
  const { member, digest } = backend('./lib/domains/marriage/pair-evidence');
  const [a, b] = await db.runTransaction(tx => Promise.all([
    member(db, tx, left), member(db, tx, right),
  ]), { readOnly: true });
  const revision = digest(JSON.stringify([a.stamp, b.stamp].sort()));
  for (const [owner, other] of [[a, b], [b, a]]) {
    await db.doc('MATCHES/' + owner.uid).set({ matches: [{
      id: other.uid, participantStamp: owner.stamp, candidateStamp: other.stamp, ai_score: 100,
    }] });
    assert.deepEqual(await overview(owner.uid), []);
    const request = { matchedUserId: other.uid, revision };
    await assert.rejects(invoke('acceptMatch', owner.uid, request), { code: 'failed-precondition' });
  }
}

async function checkNetwork({ db, auth, link, provider, browser, url }) {
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  process.env.JM_IDENTITY_ENVIRONMENT = 'sandbox';
  const { uid: direct, wali: wa } = await seedParticipant(db, auth, provider, 'male', 'female');
  const { uid: invited, wali } = await seedParticipant(db, auth, provider, 'female', 'male');
  const campaign = db.doc('REGISTRATION_CAMPAIGNS/' + link.campaignId);
  const before = (await campaign.get()).get('signups');
  await recordReferral.run({ auth: caller(invited), data: { code: link.code, consent: true } });
  assert.equal((await campaign.get()).get('signups'), before + 1);

  const probe = networkProbe(direct, invited);
  probe('registered');
  for (const uid of [direct, invited]) {
    await setNetworkParticipation.run({
      auth: caller(uid), data: { enabled: true, consentVersion: 'unified-network-v1', expectedRevision: null },
    });
  }
  await provider.finish(direct, 28);
  await connectWali(provider, direct, wa);
  const queue = db.doc('MATCHING_REFRESH_QUEUE/' + invited);
  const previous = (await queue.get()).get('requestId');
  const unverified = await provider.sessionOf(invited);
  unverified.status = 'verified';
  await provider.deliver(unverified);
  const projection = db.doc('IDENTITY_STATUS/' + invited);
  assert.equal((await projection.get()).get('status'), 'incomplete');
  await provider.start(invited);
  const mismatched = await provider.sessionOf(invited);
  mismatched.client_reference_id = direct;
  await assert.rejects(provider.deliver(mismatched), /Invalid verification session/);
  assert.equal((await projection.get()).get('status'), 'requires_input');
  mismatched.client_reference_id = invited;
  const minor = await provider.finish(invited, 17);
  probe('underage');
  await provider.start(invited);
  const adult = await provider.finish(invited, 28);
  await connectWali(provider, invited, wali);
  assert.notEqual(minor.id, adult.id);
  const proof = db.doc('ID_VERIFICATIONS/' + invited);
  const originalProof = await proof.get();
  const verified = originalProof.data();
  const publicStatus = (await projection.get()).data();
  assert.ok(Number.isSafeInteger(publicStatus.validUntil));
  for (const fields of [{ sessionId: 'private' }, { role: 'waliId' }, { status: 'processing' }]) {
    await projection.set({ ...publicStatus, ...fields });
    assert.deepEqual(await provider.start(invited), { status: 'verified' });
    assert.deepEqual((await projection.get()).data(), publicStatus);
    assert.ok((await proof.get()).updateTime.isEqual(originalProof.updateTime));
  }
  assert.deepEqual(Object.keys(verified.ageProof).sort(), ['checkedAt', 'sessionId', 'years']);
  assert.equal(verified.ageProof.years, 28);
  assert.equal(verified.verificationMetadata.attempts, 3);
  assert.equal((await db.doc('ID_SESSION_OWNERS/' + minor.id).get()).exists, false);
  assert.equal(verified.ageProof.sessionId, adult.id);
  assert.equal((await db.doc('USER_INFO/' + invited).get()).get('age'), 26);
  const enrolled = (await queue.get()).get('requestId');
  assert.notEqual(enrolled, previous);
  await provider.deliver(minor, 'redacted');
  await provider.deliver(adult, 'processing');
  assert.equal((await queue.get()).get('requestId'), enrolled);
  assert.deepEqual((await proof.get()).data(), verified);
  const { member } = backend('./lib/domains/marriage/pair-evidence');
  const current = () => db.runTransaction(tx => member(db, tx, invited), { readOnly: true });
  const waliProfile = db.doc('USER_INFO/' + wali);
  const registered = (await waliProfile.get()).data();
  assert.equal((await current()).wali, wali);
  for (const profile of [null, { ...registered, userId: direct }, { ...registered, status: 'suspended' }]) {
    if (profile) await waliProfile.set(profile);
    else await waliProfile.delete();
    assert.equal(await current(), null);
    probe('unavailableWali');
    if (!profile || profile.userId !== wali) {
      await assert.rejects(invoke('manageWali', wali, { action: 'list' }), { code: 'failed-precondition' });
    }
  }
  await waliProfile.set(registered);
  assert.equal((await current()).wali, wali);
  probe('enrolled');

  const stale = await introductions(db, direct, invited, wa, wali, probe);
  const profile = db.doc('USER_INFO/' + direct);
  const original = (await profile.get()).get('preferences');
  const edit = data => setPartnerPreferences.run({ auth: caller(direct), data });
  const change = { requestId: randomUUID(), expectedRevision: original.revision, ageRange: original.ageRange,
    geography: { ...original.geography, maxDistanceKm: 63 } };
  const { checkConversation } = require('./conversation.cjs');
  await checkConversation({ browser, db, auth, url, direct, invited, wa, wali, invalidate: () => edit(change) });
  await stale.assertStale();
  const directQueue = db.doc('MATCHING_REFRESH_QUEUE/' + direct);
  const saved = (await directQueue.get()).get('requestId');
  await edit(change);
  assert.equal((await directQueue.get()).get('requestId'), saved);
  await assert.rejects(edit({ ...change, requestId: randomUUID() }), { code: 'aborted' });
  await assert.rejects(edit({ ...change, ageRange: { min: 18, max: 30 } }), { code: 'aborted' });
  probe('preferenceEdit');
  await incompatibleRows(db, direct, invited);
  const restore = { ...change, requestId: randomUUID().toUpperCase(), expectedRevision: change.requestId,
    geography: original.geography };
  await edit(restore);
  const restored = await profile.get();
  const refresh = (await directQueue.get()).get('requestId');
  assert.notEqual(refresh, saved);
  const retired = profile.collection('RETIRED_PREFERENCE_REVISIONS');
  for (const id of [original.revision, change.requestId]) {
    assert.deepEqual((await retired.doc(id.toLowerCase()).get()).data(), { retired: true });
    for (const requestId of [id, id.toUpperCase()]) {
      await assert.rejects(edit({ ...change, requestId, expectedRevision: restore.requestId }), { code: 'aborted' });
    }
  }
  await assert.rejects(edit({ ...change, requestId: restore.requestId.toLowerCase(),
    expectedRevision: restore.requestId }), { code: 'aborted' });
  await assert.rejects(edit(change), { code: 'aborted' });
  assert.deepEqual(await edit(restore), { revision: restore.requestId });
  assert.equal((await profile.get()).updateTime.isEqual(restored.updateTime), true);
  assert.equal((await directQueue.get()).get('requestId'), refresh);
  const guardian = await provider.sessionOf(wali);
  await provider.deliver(guardian, 'redacted');
  assert.notEqual((await queue.get()).get('requestId'), enrolled);
  probe('revoked');
  await provider.start(wali);
  await provider.finish(wali, 46);
  probe('enrolled');
  const withdrawn = await introductions(db, direct, invited, wa, wali, probe);
  const withdrawal = await setNetworkParticipation.run({ auth: caller(invited), data: { enabled: false } });
  probe('withdrawn');
  await withdrawn.assertStale();
  await assert.rejects(invoke('unmatch', direct, { matchedUserId: invited, revision: stale.revision }),
    { code: 'failed-precondition' });
  await invoke('unmatch', direct, { matchedUserId: invited, revision: withdrawn.revision }, {});
  await invoke('unmatch', direct, { matchedUserId: invited, revision: withdrawn.revision }, {});
  await setNetworkParticipation.run({
    auth: caller(invited),
    data: { enabled: true, consentVersion: 'unified-network-v1', expectedRevision: withdrawal.revision },
  });
  probe('excluded');
  assert.deepEqual(await overview(direct), []);

  const expired = new Date(Date.now() - 365 * 86400000);
  await proof.update({ 'ageProof.checkedAt': expired });
  await assert.rejects(invoke('getMatchSummary', invited), { code: 'permission-denied' });
  const { getIdentityStatus } = backend('./lib/domains/identity-verification/status');
  assert.deepEqual(await getIdentityStatus.run({
    auth: { uid: proof.id, token: { email_verified: true } }, data: {},
  }), { status: 'expired' });
  await provider.deliver(adult);
  assert.equal((await proof.get()).get('ageProof.checkedAt').toMillis(), expired.getTime());
  assert.equal((await provider.start(invited)).status, 'requires_input');
  assert.notEqual((await provider.sessionOf(invited)).id, adult.id);
  await provider.deliver(adult);
  assert.equal((await projection.get()).get('status'), 'requires_input');
  const next = await seedParticipant(db, auth, provider, 'female', 'male');
  await setNetworkParticipation.run({
    auth: caller(next.uid), data: { enabled: true, consentVersion: 'unified-network-v1', expectedRevision: null },
  });
  await provider.finish(next.uid, 28);
  await connectWali(provider, next.uid, next.wali);
  probe('refresh', next.uid);
  const { checkProposals } = require('./proposals.cjs');
  await checkProposals({ db, auth, browser, url, direct, other: next.uid });
  probe('excluded', next.uid);
}

module.exports = { checkNetwork, networkProbe, seedParticipant };
