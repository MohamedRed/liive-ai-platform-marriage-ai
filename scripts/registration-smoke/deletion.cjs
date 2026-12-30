const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { seedParticipant, networkProbe } = require('./network.cjs');
const { connectWali } = require('./wali.cjs');
const { invoke, introductions } = require('./introductions.cjs');
const users = require('../../functions-nodejs/lib/domains/users');
const { receiptFor, countSignup } = require('../../functions-nodejs/lib/domains/users/referrals');

async function verifiedPair(fixture) {
  const { db, auth, provider } = fixture;
  const a = await seedParticipant(db, auth, provider, 'male', 'female');
  const b = await seedParticipant(db, auth, provider, 'female', 'male');
  for (const { uid, wali } of [a, b]) {
    await provider.finish(uid, 28);
    await connectWali(provider, uid, wali);
    await users.setNetworkParticipation.run({
      auth: { uid, token: {} }, data: { enabled: true, consentVersion: 'unified-network-v1', expectedRevision: null },
    });
  }
  const probe = networkProbe(a.uid, b.uid);
  probe('enrolled');
  const approved = await introductions(db, a.uid, b.uid, a.wali, b.wali, probe);
  return { a, b, probe, approved };
}

async function removeInBrowser(browser, url, auth, uid, email, password) {
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
    ? route.continue() : route.abort());
  try {
    await page.goto(new URL('/dashboard/onboarding', url).href);
    await page.evaluate(([address, value]) => window.signInFixture(address, value), [email, password]);
    const open = page.getByRole('button', { name: 'Delete my account' });
    const dialog = page.getByRole('dialog');
    const confirm = dialog.getByRole('button', { name: 'Permanently delete my account' });
    for (const [width, lang] of [[1440, 'en'], [360, 'ar'], [320, 'fr'], [390, 'sv']]) {
      await page.setViewportSize({ width, height: 850 });
      await page.locator('main select').selectOption(lang);
      await page.locator('.jm-delete-entry button').click();
      assert.equal(await dialog.getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
      assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
      assert.ok(await dialog.locator('footer button').last().isDisabled());
      if (process.env.CAPTURE_DIR) {
        await dialog.screenshot({ path: process.env.CAPTURE_DIR + '/removal-' + lang + '.png' });
      }
      await dialog.getByRole('checkbox').check();
      await dialog.locator('footer button').first().click();
    }
    assert.equal((await auth.getUser(uid)).uid, uid);
    await page.locator('main select').selectOption('en');
    await open.click();
    assert.ok(await confirm.isDisabled());
    await dialog.getByRole('checkbox').check();
    delete process.env.JM_IDENTITY_ENVIRONMENT;
    try {
      await confirm.click();
      await dialog.getByRole('alert').waitFor();
      assert.ok(await confirm.isDisabled());
      assert.equal((await auth.getUser(uid)).uid, uid);
    } finally {
      process.env.JM_IDENTITY_ENVIRONMENT = 'sandbox';
    }
    await dialog.getByRole('checkbox').check();
    await confirm.click();
    await dialog.waitFor({ state: 'hidden' });
    await assert.rejects(auth.getUser(uid), { code: 'auth/user-not-found' });
  } finally {
    await page.close();
  }
}

async function checkInterruptedRemoval({ auth, db, provider }) {
  // Pause cleanup after its first transaction, before it revokes verified links.
  for (const action of ['unlink', 'delete']) {
    const { uid, wali } = await seedParticipant(db, auth, provider, 'male', 'female');
    await provider.finish(uid, 28);
    await connectWali(provider, uid, wali);
    const queue = db.doc('MATCHING_REFRESH_QUEUE/' + uid);
    const relation = db.doc('USER_WALI_RELATION_VERIFICATIONS/' + uid + '_' + wali);
    const { assignments: [linked] } = await invoke('manageWali', wali, { action: 'list' });
    assert.equal(linked.stage, 'linked');
    assert.equal((await queue.get()).get('pending'), true);
    await db.batch()
      .set(db.doc('USER_INFO/' + uid), { userMetadata: { isDeleted: true }, revokedAt: new Date() })
      .delete(queue).commit();
    if (action === 'unlink') {
      await invoke('manageWali', wali, { action: 'remove', reference: linked.reference });
    } else {
      const account = await auth.getUser(wali);
      await auth.deleteUser(wali);
      await users.deleteRegistrationReceipt.run(account, {});
    }
    assert.equal((await relation.get()).get('status'), 'revoked');
    assert.equal((await queue.get()).exists, false, 'Late wali ' + action + ' recreated deleted work');
  }
  console.log('Late wali removal and deletion during participant cleanup passed.');
}

async function checkDeletion(fixture, browser) {
  const { db, auth, provider, link } = fixture;
  assert.equal(db.projectId, 'demo-just-married');
  assert.equal(auth.app.options.projectId, db.projectId);
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  process.env.JM_IDENTITY_ENVIRONMENT = 'sandbox';

  await checkInterruptedRemoval(fixture);
  for (const role of ['uid', 'wali']) {
    const { a, b, probe, approved } = await verifiedPair(fixture);
    const uid = b[role];
    const oldSession = await provider.sessionOf(uid);
    const email = randomUUID() + '@example.invalid';
    const password = randomUUID();
    const account = await auth.updateUser(uid, { email, password, emailVerified: true });
    const session = await fetch('http://127.0.0.1:9198/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=demo-key', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, returnSecureToken: true }),
    });
    assert.ok(session.ok);
    const { idToken } = await session.json();
    const requestDocument = (path, method = 'GET') => fetch(
      'http://127.0.0.1:8876/v1/projects/demo-just-married/databases/(default)/documents/' + path,
      { method, headers: { authorization: 'Bearer ' + idToken } });
    const profile = db.doc('USER_INFO/' + uid);
    assert.equal((await requestDocument(profile.path)).status, 200);
    const retired = profile.collection('RETIRED_PREFERENCE_REVISIONS');
    const marker = retired.doc(randomUUID());
    const otherMarker = db.doc('USER_INFO/' + a.uid).collection(retired.id).doc(marker.id);
    await Promise.all([marker.create({ retired: true }), otherMarker.create({ retired: true })]);
    assert.equal((await requestDocument(marker.path)).status, 403);
    assert.equal((await requestDocument(marker.path, 'DELETE')).status, 403);
    const relation = db.doc('USER_WALI_RELATION_VERIFICATIONS/' + b.uid + '_' + b.wali);
    const queue = db.doc('MATCHING_REFRESH_QUEUE/' + b.uid);
    const previous = (await queue.get()).get('requestId');
    const generation = randomUUID().replaceAll('-', '');
    const ledger = db.doc('MATCHING_REFRESH_VECTOR_LEDGER/' + generation);
    const active = db.doc('MATCHING_REFRESH_ACTIVE/' + uid);
    const evidence = db.doc('MATCHING_REFRESH_EVIDENCE/' + uid);
    const nested = evidence.collection('generations').doc(generation).collection('candidate_scores').doc(a.uid);
    const catalog = db.doc('MATCHING_REFRESH_CONTROL/catalog');
    const before = (await catalog.get()).get('revision') ?? 0;
    const vectorOwner = role === 'uid' ? uid : a.uid;
    await Promise.all([
      active.set({ generationId: generation, answerCache: ['synthetic'] }),
      ledger.set({ state: 'active', userId: vectorOwner, vectorIds: ['synthetic'] }),
      evidence.set({ activeGenerationId: generation }), nested.set({ score: 0.5 }),
    ]);
    await db.doc('ANSWER_REVISIONS/' + uid).set({ updatedAt: new Date() });
    const answer = db.collection('QA_EDIT_LOGS').doc();
    const outbox = db.collection('MATCHING_EVENT_OUTBOX').doc();
    const receipt = receiptFor(db, uid);
    await Promise.all([outbox.set({ userId: uid }), answer.set({ userId: uid }), receipt.set({ counted: true })]);
    if (role === 'uid') {
      const batch = db.batch();
      for (let i = 0; i < 105; i++) {
        batch.set(db.collection('QA_EDIT_LOGS').doc(), { userId: uid });
        batch.set(retired.doc(randomUUID()), { retired: true });
      }
      await batch.commit();
      await removeInBrowser(browser, fixture.url, auth, uid, email, password);
    } else {
      const token = await auth.verifyIdToken(idToken);
      const preflight = data => users.checkAccountRemoval.run({ auth: { uid, token }, data });
      await assert.rejects(preflight({ uid: a.uid }), { code: 'failed-precondition' });
      const { projectId } = await preflight({});
      assert.equal(projectId, db.projectId);
      const removed = await fetch('http://127.0.0.1:9198/identitytoolkit.googleapis.com/v1/accounts:delete?key=demo-key', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ idToken }), redirect: 'error',
      });
      assert.equal(removed.status, 200);
      assert.equal((await removed.json()).kind, 'identitytoolkit#DeleteAccountResponse');
      await assert.rejects(auth.getUser(uid), { code: 'auth/user-not-found' });
      assert.equal((await auth.getUser(a.uid)).uid, a.uid);
    }
    // Only Auth and Firestore run locally. Dispatch the actual v1 trigger after
    // deleting this fixture, then replay it exactly as a retried delivery.
    const deliver = () => users.deleteRegistrationReceipt.run(account, {});
    await deliver();
    const changed = (await queue.get()).get('requestId');
    assert.notEqual(changed, previous);
    await deliver();
    assert.equal((await queue.get()).get('requestId'), changed);
    assert.equal((await active.get()).exists, false);
    assert.equal((await evidence.get()).exists, false);
    assert.equal((await nested.get()).exists, false);
    assert.equal((await evidence.collection('generations').get()).empty, true);
    assert.equal((await catalog.get()).get('revision'), before + 1);
    const entry = (await ledger.get()).data();
    if (role === 'uid') {
      assert.equal(entry.state, 'retired');
      assert.equal(entry.cleanupAfter.toMillis() > Date.now(), true);
      assert.equal((await queue.get()).exists, false);
    } else {
      assert.equal(entry.state, 'active');
      assert.equal(entry.cleanupAfter, undefined);
      assert.equal((await queue.get()).get('pending'), true);
    }
    await users.createUserDocuments.run(account, {});
    await provider.deliver(oldSession);
    await countSignup(db, uid, Date.now(), { code: link.code, consent: true });
    assert.ok((await db.collection('QA_EDIT_LOGS').where('userId', '==', uid).get()).empty);
    assert.ok((await retired.get()).empty);
    assert.deepEqual((await otherMarker.get()).data(), { retired: true });
    assert.equal((await relation.get()).get('status'), 'revoked');
    const tombstone = (await profile.get()).data();
    assert.deepEqual(Object.keys(tombstone).sort(), ['revokedAt', 'userMetadata']);
    assert.equal(tombstone.userMetadata.isDeleted, true);
    for (const path of [receipt.path, answer.path, outbox.path, 'ID_SESSION_OWNERS/' + oldSession.id,
      ...['QAS', 'ANSWER_REVISIONS', 'ID_VERIFICATIONS', 'USER_SETTINGS', 'IDENTITY_STATUS', 'WALI_INFO', 'MATCHES'].map(name => name + '/' + uid)]) {
      assert.equal((await db.doc(path).get()).exists, false);
    }
    for (const name of ['USER_INFO', 'QAS', 'ANSWER_REVISIONS', 'USER_SETTINGS', 'IDENTITY_STATUS', 'NEXT_QUESTION_SUGGESTIONS']) {
      assert.equal((await requestDocument(name + '/' + uid)).status, 403);
    }
    const stale = { uid, token: {} };
    const denied = { code: 'failed-precondition' };
    await assert.rejects(users.setNetworkParticipation.run({
      auth: stale, data: { enabled: true, consentVersion: 'unified-network-v1', expectedRevision: null },
    }), denied);
    await assert.rejects(users.updateUserSettings.run({ auth: stale, data: {} }), denied);
    await assert.rejects(invoke('registerNotificationDevice', uid, { fcmToken: 'fixture' }), denied);
    for (const action of ['blockMarriageUser', 'blockAndReportMarriageUser', 'reportMarriageUser']) {
      await assert.rejects(invoke(action, uid, { targetUserId: a.uid }), denied);
    }
    await assert.rejects(provider.start(uid), denied);
    assert.equal((await db.doc('ID_VERIFICATIONS/' + a.uid).get()).get('status'), 'verified');
    probe('revoked');
    assert.equal((await evidence.collection('generations').get()).empty, true);
    await approved.assertStale();
    console.log('Auth deletion, stale session, revoked contact, cleanup and replay passed for ' + role + '.');
  }
}
module.exports = { checkDeletion };
