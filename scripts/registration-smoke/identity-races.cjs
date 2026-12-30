const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { startVerification } = require('../../functions-nodejs/lib/domains/identity-verification/sessions');

async function checkIdentityRaces({ db, provider }) {
  const localProjects = { 'demo-just-married': '127.0.0.1:8876', 'demo-jm-routing': '127.0.0.1:8877' };
  assert.ok(Object.hasOwn(localProjects, db.projectId));
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, localProjects[db.projectId]);
  for (const change of ['redaction', 'replacement', 'deletion', 'role', 'lost binding', 'other owner', 'other role', 'revised', 'new proof']) {
    const uid = randomUUID();
    const account = db.doc('USER_INFO/' + uid);
    const proof = db.doc('ID_VERIFICATIONS/' + uid);
    const view = db.doc('IDENTITY_STATUS/' + uid);
    await account.create({ userId: uid });
    await provider.start(uid);
    const active = await provider.sessionOf(uid);
    const owner = db.doc('ID_SESSION_OWNERS/' + active.id);
    let after;
    const delayed = {
      async retrieve(id) {
        assert.equal(id, active.id);
        const snapshot = { ...active };
        if (change === 'redaction' || change === 'replacement') {
          await provider.deliver(active, 'redacted');
          if (change === 'replacement') await provider.start(uid);
        } else if (change === 'deletion') {
          await account.update({ 'userMetadata.isDeleted': true });
        } else if (change === 'role') {
          await db.doc('WALI_INFO/' + uid).create({ waliId: uid });
        } else if (change === 'lost binding') {
          await owner.delete();
        } else if (change === 'other owner') {
          await owner.update({ uid: randomUUID() });
        } else if (change === 'other role') {
          await owner.update({ role: 'waliId' });
        } else if (change === 'revised') {
          await proof.update({ 'verificationMetadata.attempts': 2 });
        } else if (change === 'new proof') {
          await provider.finish(uid, 31);
        }
        after = await db.getAll(proof, view, owner);
        return snapshot;
      },
    };
    await assert.rejects(startVerification(db, delayed, uid, 'https://example.invalid/dashboard/onboarding'),
      error => ['aborted', 'failed-precondition'].includes(error.code),
      'A delayed verification link escaped after ' + change);
    assert.ok(after, 'The competing change must commit first');
    const current = await db.getAll(proof, view, owner);
    for (const [i, doc] of current.entries()) {
      assert.equal(doc.exists, after[i].exists);
      if (doc.exists) assert.ok(doc.updateTime.isEqual(after[i].updateTime));
    }
  }
  console.log('Delayed verification links were withheld after account, role, owner and session changes.');
}

module.exports = { checkIdentityRaces };
