const assert = require('node:assert/strict');
const { account } = require('./wali.cjs');
const { member, pairVersion } = require('../../functions-nodejs/lib/domains/marriage/pair-evidence');

const roles = ['memberA', 'memberB', 'waliA', 'waliB'];

async function verify(provider, user, age) {
  await provider.start(user.uid);
  await provider.finish(user.uid, age);
}

async function propose(db, users) {
  // Synthetic ranking only. Resolve the real linked accounts and use their exact evidence stamps.
  return db.runTransaction(async tx => {
    const [left, right] = await Promise.all([users.memberA, users.memberB].map(u => member(db, tx, u.uid)));
    assert.ok(left && right && left.wali === users.waliA.uid && right.wali === users.waliB.uid);
    const revision = pairVersion(left, right);
    assert.ok(revision);
    for (const [owner, other] of [[left, right], [right, left]]) {
      tx.create(db.doc('MATCHES/' + owner.uid), { matches: [{
        id: other.uid, participantStamp: owner.stamp, candidateStamp: other.stamp, ai_score: 84,
      }] });
    }
    return revision;
  });
}

async function verifyClosure(db, users, revision, closer, action) {
  const rows = await db.collection('MATCH_DECISIONS').where('revision', '==', revision).get();
  assert.equal(rows.size, 1);
  if (action === 'end') {
    assert.equal(rows.docs[0].get('closed'), closer.startsWith('wali') ? 'wali_declined' : 'unmatched');
  } else if (action === 'remove') {
    const link = await db.doc('USER_WALI_RELATION_VERIFICATIONS/' + users.memberA.uid + '_' + users.waliA.uid).get();
    assert.equal(link.get('status'), 'revoked');
  } else {
    assert.equal(action, 'report');
    const reports = await db.collection('USER_SAFETY_REPORTS').where('reporterUserId', '==', users[closer].uid).get();
    assert.equal(reports.size, 1);
    assert.ok(reports.docs[0].get('targetUserId') === users.memberA.uid);
    assert.doesNotMatch(JSON.stringify(reports.docs[0].data()), /promenad|السبت/);
    const exclusions = await db.doc('MATCH_EXCLUSIONS/' + users[closer].uid).get();
    assert.ok(exclusions.get('excluded').includes(users.memberA.uid));
  }
}

function coordinate({ db, provider, denyOutsider, denyUnverified }, users, closer, action) {
  const steps = ['invited', 'claimed', 'attested', 'linked', 'firstAccepted', 'private',
    'mutual', 'firstReviewed', 'isolated', 'approved', 'sent', 'replied', 'checked', 'closed', 'done'];
  const waiting = new Map();
  let revision;
  return async (role, step, code) => {
    assert.equal(step, steps[0]);
    assert.ok(roles.includes(role) && !waiting.has(role));
    const sender = step === 'invited' ? 'member' : step === 'attested' ? 'wali' : null;
    if (sender && role.startsWith(sender)) assert.ok(typeof code === 'string' && /^[\w-]{24}$/.test(code));
    else assert.ok(code == null);
    let resolve;
    const ready = new Promise(done => { resolve = done; });
    waiting.set(role, { code, resolve });
    if (waiting.size === roles.length) {
      // Only a claimed wali can start the synthetic identity check for that role.
      if (step === 'claimed') {
        for (const wali of [users.waliA, users.waliB]) await verify(provider, wali, 52);
      }
      if (step === 'linked') revision = await propose(db, users);
      if (step === 'approved') {
        await denyOutsider(revision);
        await denyUnverified(users, revision);
      }
      if (step === 'done') await verifyClosure(db, users, revision, closer, action);
      steps.shift();
      for (const [name, pending] of waiting) {
        const partner = sender && !name.startsWith(sender) ? waiting.get(sender + name.slice(-1)) : null;
        pending.resolve({ ok: true, ...(partner && { code: partner.code }),
          ...(step === 'checked' && { action: name === closer ? action : 'wait' }) });
      }
      waiting.clear();
    }
    return ready;
  };
}

async function checkIntroductions(fixture, launch, serve) {
  assert.equal(fixture.db.projectId, 'demo-just-married');
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  for (const [first, closer, action] of [
    ['iOS', 'waliB', 'end'], ['Android', 'memberA', 'end'],
    ['Android', 'memberB', 'report'], ['iOS', 'waliA', 'remove'],
  ]) {
    const second = first === 'iOS' ? 'Android' : 'iOS';
    const users = {};
    for (const role of roles) users[role] = await account(fixture);
    for (const person of [users.memberA, users.memberB]) await verify(fixture.provider, person, 28);
    const grants = new Map();
    const synchronize = coordinate(fixture, users, closer, action);
    const clients = roles.map(role => {
      const platform = ['memberA', 'waliB'].includes(role) ? first : second;
      return { platform, role, child: launch(platform, role), failures: [] };
    });
    try {
      await Promise.all(clients.map(({ platform, role, child, failures }) =>
        serve(child, platform, { ...fixture, user: users[role], failures, grants },
          (step, code) => synchronize(role, step, code))));
    } finally {
      for (const { child } of clients) child.kill();
    }
    const seats = Array.from(grants.values());
    assert.deepEqual(seats.map(grant => grant.seat).sort(), ['seat-0', 'seat-1', 'seat-2', 'seat-3']);
    assert.equal(new Set(seats.map(grant => grant.room)).size, roles.length);
    for (const { failures, role } of clients) {
      const expected = ['livekitToken/failed-precondition', 'livekitToken/failed-precondition',
        'getSupervisedChatMessages/failed-precondition'];
      if (role.startsWith('member')) expected.push('sendSupervisedChatMessage/failed-precondition');
      assert.deepEqual(failures, expected);
    }
    console.log('Four-role access revoked by', closer, 'using', action);
  }
  console.log('Cross-platform invitations, independent approvals, video grants, supervised chat, retries and revocation passed.');
}

module.exports = { checkIntroductions };
