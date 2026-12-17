const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { createRequire } = require('node:module');
const { join } = require('node:path');
const backend = createRequire(join(__dirname, '../../functions-nodejs/package.json'));
const { RelationshipType } = backend('@livve-1/database-types');
const { buildVerifiedWaliRelationPayload } = backend('./lib/domains/marriage/wali-verification');
const { initializeRegistration } = backend('./lib/domains/users/registration');
const { recordReferral, setNetworkParticipation } = backend('./lib/domains/users');

const caller = (uid) => ({ uid, token: { firebase: { sign_in_provider: 'password' } } });

async function seedParticipant(db, auth, gender, lookingFor) {
  const uid = randomUUID();
  const user = await auth.createUser({
    uid, email: uid + '@example.invalid', emailVerified: true, password: randomUUID(),
  });
  await initializeRegistration(db, user);

  // Fixtures stand in only for external verification, never for eligibility.
  const wali = randomUUID();
  const proof = buildVerifiedWaliRelationPayload(uid, wali, Object.values(RelationshipType)[0], new Date());
  const batch = db.batch();
  batch.update(db.doc('USER_INFO/' + uid), { age: 26, gender, lookingFor: [lookingFor] });
  batch.create(db.doc('ID_VERIFICATIONS/' + uid), { status: 'verified', userId: uid });
  batch.create(db.doc('ID_VERIFICATIONS/' + wali), { status: 'verified', waliId: wali });
  batch.create(db.doc('USER_WALI_RELATION_VERIFICATIONS/' + uid + '_' + wali), proof);
  await batch.commit();
  return uid;
}

async function checkNetwork({ db, auth, link }) {
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  const direct = await seedParticipant(db, auth, 'male', 'female');
  const invited = await seedParticipant(db, auth, 'female', 'male');
  const campaign = db.doc('REGISTRATION_CAMPAIGNS/' + link.campaignId);
  const before = (await campaign.get()).get('signups');
  await recordReferral.run({ auth: caller(invited), data: { code: link.code, consent: true } });
  assert.equal((await campaign.get()).get('signups'), before + 1);

  const probe = (state) => execFileSync('python3', [join(__dirname, 'network.py'), state, direct, invited], {
    stdio: 'inherit', env: { ...process.env, PYTHONPATH: process.cwd() },
  });
  probe('registered');
  for (const uid of [direct, invited]) {
    await setNetworkParticipation.run({
      auth: caller(uid), data: { enabled: true, consentVersion: 'unified-network-v1' },
    });
  }
  probe('enrolled');
  await setNetworkParticipation.run({ auth: caller(invited), data: { enabled: false } });
  probe('withdrawn');
}

module.exports = { checkNetwork };
