const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { initializeRegistration } = require('../../functions-nodejs/lib/domains/users/registration');
const { getNetworkParticipation, getPartnerPreferences, setNetworkParticipation } = require('../../functions-nodejs/lib/domains/users');
const { manageWali } = require('../../functions-nodejs/lib/domains/marriage');

const run = (uid, action, fields, token = { email_verified: true }) =>
  manageWali.run({ auth: { uid, token }, data: { action, ...fields } });
const list = async uid => (await run(uid, 'list')).assignments;
const denied = action => assert.rejects(action, { code: 'failed-precondition' });
const optIn = uid => setNetworkParticipation.run({
  auth: { uid, token: {} }, data: { enabled: true, consentVersion: 'unified-network-v1', expectedRevision: null },
});

async function account({ db, auth }) {
  const email = randomUUID() + '@example.invalid';
  const password = randomUUID();
  const user = await auth.createUser({ email, emailVerified: true, password });
  await initializeRegistration(db, user);
  return { email, password, uid: user.uid };
}

async function checkWali(fixture) {
  const { db, provider } = fixture;
  assert.equal(db.projectId, 'demo-just-married');
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  process.env.JM_IDENTITY_ENVIRONMENT = 'sandbox';
  const { uid } = await account(fixture);
  const { uid: wali } = await account(fixture);
  const { uid: other } = await account(fixture);
  const invite = () => run(uid, 'invite', { relationship: 'brother' });
  const claim = (person, code, relationship = 'brother') => run(person, 'claim', { code, relationship, waliOnly: true });
  const confirm = (person, reference, code) => run(person, 'confirm', { reference, code, confirmRelationship: true });
  const attest = (person, reference) => run(person, 'attest', { reference, confirmRelationship: true });
  const remove = (person, reference) => run(person, 'remove', { reference });
  const privateRow = db.doc('WALI_INVITATIONS/' + uid);
  const link = db.doc('USER_WALI_RELATION_VERIFICATIONS/' + uid + '_' + wali);
  await denied(invite());
  const fresh = { wali: false, verified: false, canClaim: true, assignments: [] };
  assert.deepEqual(await run(wali, 'list'), fresh);
  assert.deepEqual(await run(wali, 'list', {}, {}), { ...fresh, canClaim: false });
  await provider.start(uid);
  assert.deepEqual(await run(uid, 'list'), { ...fresh, canClaim: false });
  await provider.finish(uid, 28);
  assert.deepEqual(await run(uid, 'list'), { ...fresh, verified: true, canClaim: false });
  await optIn(uid);
  const queue = db.doc('MATCHING_REFRESH_QUEUE/' + uid);
  const original = (await queue.get()).get('requestId');
  await assert.rejects(run(uid, 'invite', { userId: other, relationship: 'father' }), { code: 'invalid-argument' });
  await denied(run(uid, 'invite', { relationship: 'brother' }, { email_verified: false }));
  assert.equal((await privateRow.get()).exists, false);
  const phone = { firebase: { sign_in_provider: 'phone' }, phone_number: '+16505550123' };
  const expired = await run(uid, 'invite', { relationship: 'brother' }, phone);
  await privateRow.update({ expiresAt: new Date(0) });
  await denied(claim(wali, expired.code));
  assert.deepEqual(await list(uid), []);
  const invitation = await invite();
  assert.equal(JSON.stringify((await privateRow.get()).data()).includes(invitation.code), false);
  await denied(invite());
  await denied(claim(uid, invitation.code));
  await denied(claim(wali, invitation.code, 'father'));
  const [old] = await list(uid);
  await assert.rejects(run(wali, 'claim', { code: invitation.code, relationship: 'brother' }), { code: 'invalid-argument' });
  await denied(run(wali, 'claim', { code: invitation.code, relationship: 'brother', waliOnly: true }, {}));
  await claim(wali, invitation.code);
  await denied(claim(other, invitation.code));
  await denied(remove(uid, old.reference));
  assert.equal((await db.doc('WALI_INFO/' + other).get()).exists, false);
  assert.deepEqual((await db.doc('IDENTITY_STATUS/' + wali).get()).data(), { role: 'waliId', status: 'start' });
  await denied(optIn(wali));
  for (const handler of [getNetworkParticipation, getPartnerPreferences]) {
    await denied(handler.run({ auth: { uid: wali, token: {} }, data: {} }));
  }
  const [claimed] = await list(wali);
  assert.deepEqual(await run(wali, 'list'), { ...fresh, wali: true, assignments: [claimed] });
  assert.equal(claimed.stage, 'claimed');
  assert.deepEqual(Object.keys(claimed).sort(), ['reference', 'relationship', 'stage']);
  await denied(attest(wali, claimed.reference));
  await provider.start(wali);
  await provider.finish(wali, 46);
  assert.deepEqual(await run(wali, 'list'), { ...fresh, wali: true, verified: true, assignments: [claimed] });
  await denied(attest(uid, claimed.reference));
  await denied(attest(other, claimed.reference));
  await denied(remove(other, claimed.reference));
  const consent = { reference: claimed.reference, confirmRelationship: true };
  await denied(run(wali, 'attest', consent, {}));
  assert.deepEqual(await list(wali), [claimed]);
  const first = await run(wali, 'attest', consent, phone);
  await denied(attest(wali, claimed.reference));
  const [renew] = await list(wali);
  const second = await attest(wali, renew.reference);
  assert.equal((await link.get()).exists, false);
  const [pending] = await list(uid);
  assert.equal(pending.stage, 'answered');
  assert.equal(JSON.stringify((await privateRow.get()).data()).includes(second.code), false);
  const approve = { reference: pending.reference, code: second.code, confirmRelationship: true };
  await denied(run(uid, 'confirm', approve, { phone_number: phone.phone_number }));
  assert.deepEqual(await list(uid), [pending]);
  assert.equal((await link.get()).exists, false);
  await denied(confirm(uid, pending.reference, first.code));
  await denied(confirm(other, pending.reference, second.code));
  await denied(confirm(wali, pending.reference, second.code));
  const attempts = await Promise.allSettled([1, 2].map(() => confirm(uid, pending.reference, second.code)));
  assert.equal(attempts.filter(it => it.status === 'fulfilled').length, 1);
  assert.equal((await privateRow.get()).exists, false);
  assert.equal((await link.get()).get('status'), 'verified');
  const updated = (await queue.get()).get('requestId');
  assert.notEqual(original, updated);
  const [linked] = await list(uid);
  assert.equal(linked.stage, 'linked');
  await denied(invite());
  await denied(remove(other, linked.reference));
  const revokedContact = await run(wali, 'list', {}, {});
  assert.equal(revokedContact.canClaim, false);
  assert.deepEqual(revokedContact.assignments, [linked]);
  await run(wali, 'remove', { reference: linked.reference }, {});
  assert.equal((await link.get()).get('status'), 'revoked');
  assert.notEqual((await queue.get()).get('requestId'), updated);
  await denied(remove(uid, linked.reference));
  const next = await invite();
  await claim(wali, next.code);
  const answer = await attest(wali, (await list(wali))[0].reference);
  const latest = (await list(uid))[0].reference;
  const session = await provider.sessionOf(wali);
  session.redaction = { status: 'redacted' };
  await provider.deliver(session, 'redacted');
  assert.equal((await run(wali, 'list')).verified, false);
  await denied(confirm(uid, latest, answer.code));
  await run(uid, 'remove', { reference: latest }, {});
  assert.deepEqual(await list(wali), []);
  console.log('Wali invitation, role isolation, independent attestations, replay, expiry and revocation passed.');
}

async function connectWali(provider, uid, wali) {
  const relationship = 'father';
  const invitation = await run(uid, 'invite', { relationship });
  await run(wali, 'claim', { relationship, waliOnly: true, code: invitation.code });
  await provider.start(wali);
  await provider.finish(wali, 46);
  const reply = await run(wali, 'attest', {
    reference: (await list(wali))[0].reference, confirmRelationship: true,
  });
  await run(uid, 'confirm', {
    reference: (await list(uid))[0].reference, confirmRelationship: true, code: reply.code,
  });
}

module.exports = { account, checkWali, connectWali };
