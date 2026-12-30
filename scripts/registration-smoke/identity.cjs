const assert = require('node:assert/strict');
const { checkInterview } = require('./interview.cjs');
const { randomUUID } = require('node:crypto');
const { sandbox } = require('./synthetic-identity.cjs');

const { getIdentityStatus } = require('../../functions-nodejs/lib/domains/identity-verification/status');
const action = 'identityVerificationFunctions-createIdentityVerificationSession';

async function checkIdentity(page, fixture, uid, headers, endpoint, desktop) {
  const { url, calls, db, provider } = fixture;
  const { getMatchSummary } = require('../../functions-nodejs/lib/domains/marriage');
  const summary = (token = { email_verified: true }) => getMatchSummary.run({ auth: { uid, token }, data: {} });
  const readStatus = (data = {}, token = { email_verified: true }) =>
    getIdentityStatus.run({ auth: { uid, token }, data });
  await assert.rejects(readStatus({ uid }), { code: 'invalid-argument' });
  await assert.rejects(readStatus({}, { firebase: { sign_in_provider: 'anonymous' } }), { code: 'unauthenticated' });
  assert.deepEqual(await readStatus({}, {}), { status: 'verify_contact' });
  assert.deepEqual(await readStatus(), { status: 'start' });
  const onboarding = new URL('/dashboard/onboarding', url).href;
  const { checkInterviewIdentity, startVoiceInterview } = require('../../functions-nodejs/lib/domains/marriage');
  const probe = sessionId => checkInterviewIdentity.run({
    auth: { uid, token: { email_verified: true } }, data: { sessionId },
  });
  await page.goto(onboarding + '?verification_status=verified');
  const button = page.getByRole('button', { name: 'Continue to Stripe' });
  await button.waitFor();
  await assert.rejects(probe(randomUUID()), { code: 'permission-denied' });
  assert.deepEqual(calls, []);
  assert.equal(await page.getByText('Continue to my account').count(), 0);
  if (desktop) {
    await page.goto(new URL('/dashboard/assistant', url).href);
    await button.waitFor();
    assert.equal(page.url(), onboarding);
  }
  const layouts = desktop ? [[1440, 'en'], [360, 'ar']] : [[320, 'fr'], [390, 'sv']];
  for (const [width, language] of layouts) {
    await page.setViewportSize({ width, height: 900 });
    await page.locator('select').selectOption(language);
    assert.equal(await page.locator('main').getAttribute('dir'), language === 'ar' ? 'rtl' : 'ltr');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    if (process.env.CAPTURE_DIR) {
      await page.screenshot({ path: process.env.CAPTURE_DIR + '/identity-' + language + '.png', fullPage: true });
    }
  }
  await page.locator('select').selectOption('en');
  await page.route('https://verify.stripe.com/**', route => route.fulfill({ body: 'Synthetic verification' }));
  await button.click();
  await page.waitForURL('https://verify.stripe.com/**');
  assert.deepEqual(calls.splice(0), [action]);
  const session = await provider.sessionOf(uid);
  const status = db.doc('IDENTITY_STATUS/' + uid);
  assert.deepEqual(await readStatus(), { status: 'requires_input' });
  assert.equal(page.url(), session.url);
  assert.deepEqual((await status.get()).data(), { role: 'userId', status: 'requires_input' });
  for (const path of ['WALI_INVITATIONS/' + uid, 'WALI_INFO/' + uid,
    'USER_WALI_RELATION_VERIFICATIONS/' + uid + '_' + randomUUID(), 'ID_VERIFICATIONS/' + uid, 'ID_SESSION_OWNERS/' + session.id,
    'IDENTITY_STATUS/' + randomUUID(), 'IDENTITY_STATUS/' + uid]) {
    assert.equal((await fetch(endpoint + path, { headers })).status, path === status.path ? 200 : 403);
    assert.equal((await fetch(endpoint + path, {
      method: 'PATCH', headers, body: JSON.stringify({ fields: { status: { stringValue: 'verified' } } }),
    })).status, 403);
  }
  await page.goto(onboarding);
  await page.getByText('Resume verification').waitFor();
  session.status = 'processing';
  await provider.deliver(session);
  await page.getByText('Stripe is reviewing your ID').waitFor();
  assert.deepEqual(await readStatus(), { status: 'processing' });
  await provider.finish(uid, desktop ? 29 : 17);
  assert.deepEqual(await readStatus(), { status: desktop ? 'verified' : 'underage' });
  if (!desktop) {
    await assert.rejects(summary(), { code: 'permission-denied' });
    await page.getByText('You must be 18 to join').waitFor();
    assert.equal(await page.getByText('Continue to my account').count(), 0);
    assert.equal((await db.doc('ID_VERIFICATIONS/' + uid).get()).get('ageProof'), undefined);
    return;
  }
  await page.getByText('Continue to my account').click();
  await page.getByText('Protected account').waitFor();
  await assert.rejects(probe(randomUUID()), { code: 'failed-precondition' });
  assert.equal(new URL(page.url()).pathname, '/dashboard/assistant');
  assert.deepEqual(calls, []);
  await checkInterview(page, fixture, uid, endpoint, headers);
  assert.ok((await summary()).answered > 0);
  await assert.rejects(summary({}), { code: 'permission-denied' });
  const { sessionId } = await startVoiceInterview.run({
    auth: { uid, token: { email_verified: true } }, data: { language: 'sv' },
  });
  assert.deepEqual(await probe(sessionId), { verified: true });
  const validUntil = (await status.get()).get('validUntil');
  assert.ok(validUntil > Date.now());
  // A suspended tab can miss its timer without a new server write.
  await page.evaluate(deadline => {
    const now = Date.now;
    try {
      Date.now = () => deadline;
      window.dispatchEvent(new Event('pageshow'));
    } finally {
      Date.now = now;
    }
  }, validUntil);
  await page.waitForURL(onboarding);
  assert.equal(await page.getByText('Protected account').count(), 0);
  await page.getByText('Continue to my account').click();
  await page.getByText('Protected account').waitFor();
  await status.update({ validUntil: Date.now() - 1 });
  assert.deepEqual(await probe(sessionId), { verified: false });
  await page.waitForURL(onboarding);
  assert.equal(await page.getByText('Protected account').count(), 0);
  await page.getByText('Please verify your identity again').waitFor();
  await status.update({ validUntil });
  await page.getByText('Continue to my account').waitFor();
  await provider.deliver(session, 'redacted');
  await assert.rejects(summary(), { code: 'permission-denied' });
  assert.deepEqual(await readStatus(), { status: 'redacted' });
  await page.getByText('Your verification was removed').waitFor();
  await assert.rejects(probe(sessionId), { code: 'permission-denied' });
  assert.equal(await page.getByText('Protected account').count(), 0);
  assert.equal((await db.doc('ID_VERIFICATIONS/' + uid).get()).get('ageProof'), undefined);
  await provider.deliver(session, 'verified');
  assert.equal((await status.get()).get('status'), 'redacted');
}

module.exports = { action, sandbox, checkIdentity };
