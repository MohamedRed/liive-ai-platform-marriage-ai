const assert = require('node:assert/strict');
const { checkInterview } = require('./interview.cjs');
const { randomUUID } = require('node:crypto');
const { createRequire } = require('node:module');
const { join } = require('node:path');
const backend = createRequire(join(__dirname, '../../functions-nodejs/package.json'));
const { startVerification, processEvent, signedEvent } = backend('./lib/domains/identity-verification/sessions');
const Stripe = backend('stripe');

const action = 'identityVerificationFunctions-createIdentityVerificationSession';

// The only provider here is an in-memory session store. Use the real SDK for
// signature verification, without calling Stripe or handling anyone's ID.
function sandbox(db) {
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  const stripe = new Stripe('sk_test_fixture', { telemetry: false });
  const sessions = new Map();
  const requests = new Map();
  const secret = 'whsec_' + randomUUID();
  const api = {
    async create(params, { idempotencyKey }) {
      assert.equal(params.type, 'document');
      assert.deepEqual(params.options.document, {
        require_id_number: true, require_live_capture: true, require_matching_selfie: true,
      });
      assert.equal(params.return_url, 'https://example.invalid/dashboard/onboarding');
      if (requests.has(idempotencyKey)) return requests.get(idempotencyKey);
      const id = 'vs_' + randomUUID().replaceAll('-', '');
      const session = {
        id, object: 'identity.verification_session', type: params.type, livemode: false,
        client_reference_id: params.client_reference_id, status: 'requires_input',
        url: 'https://verify.stripe.com/start/' + id,
      };
      sessions.set(id, session);
      requests.set(idempotencyKey, session);
      return session;
    },
    async retrieve(id, options) {
      assert.deepEqual(options.expand, ['verified_outputs.dob']);
      return sessions.get(id);
    },
  };
  const start = (uid) => startVerification(db, api, uid, 'https://example.invalid/dashboard/onboarding');
  const sessionOf = async (uid) => sessions.get((await db.doc('ID_VERIFICATIONS/' + uid).get()).get('sessionId'));
  async function deliver(session, type = session.status) {
    const payload = JSON.stringify({
      type: 'identity.verification_session.' + type, livemode: false,
      data: { object: { object: session.object, id: session.id, livemode: false,
        status: 'verified', verified_outputs: { dob: { year: 1980, month: 1, day: 1 } } } },
    });
    const signature = stripe.webhooks.generateTestHeaderString({ payload, secret });
    await processEvent(db, api, signedEvent(stripe, Buffer.from(payload), signature, secret));
  }
  async function finish(uid, years) {
    const session = await sessionOf(uid);
    session.status = 'verified';
    session.verified_outputs = { dob: { year: new Date().getUTCFullYear() - years, month: 1, day: 1 } };
    await deliver(session);
    return session;
  }
  return { start, sessionOf, deliver, finish };
}

async function checkIdentity(page, fixture, uid, headers, endpoint, desktop) {
  const { url, calls, db, provider } = fixture;
  const onboarding = new URL('/dashboard/onboarding', url).href;
  const voiceCheck = (caller, subject = uid) =>
    page.evaluate(([agent, id]) => window.checkVoiceIdentity(agent, id), [caller, subject]);
  await page.goto(onboarding + '?verification_status=verified');
  const button = page.getByRole('button', { name: 'Continue to Stripe' });
  await button.waitFor();
  assert.equal(await voiceCheck('synthetic-agent'), 'false');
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
  assert.equal(page.url(), session.url);
  assert.deepEqual((await status.get()).data(), { role: 'userId', status: 'requires_input' });
  for (const path of ['ID_VERIFICATIONS/' + uid, 'ID_SESSION_OWNERS/' + session.id,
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
  await provider.finish(uid, desktop ? 29 : 17);
  if (!desktop) {
    await page.getByText('You must be 18 to join').waitFor();
    assert.equal(await page.getByText('Continue to my account').count(), 0);
    assert.equal((await db.doc('ID_VERIFICATIONS/' + uid).get()).get('ageProof'), undefined);
    return;
  }
  await page.getByText('Continue to my account').click();
  await page.getByText('Protected account').waitFor();
  assert.equal(await voiceCheck('synthetic-agent'), 'true');
  assert.equal(await voiceCheck('other-participant'), 'false');
  assert.equal(await voiceCheck('synthetic-agent', randomUUID()), 'false');
  assert.equal(new URL(page.url()).pathname, '/dashboard/assistant');
  assert.deepEqual(calls, []);
  await checkInterview(page, fixture, uid, endpoint, headers);
  await provider.deliver(session, 'redacted');
  await page.getByText('Your verification was removed').waitFor();
  assert.equal(await voiceCheck('synthetic-agent'), 'false');
  assert.equal(await page.getByText('Protected account').count(), 0);
  assert.equal((await db.doc('ID_VERIFICATIONS/' + uid).get()).get('ageProof'), undefined);
  await provider.deliver(session, 'verified');
  assert.equal((await status.get()).get('status'), 'redacted');
}

module.exports = { action, sandbox, checkIdentity };
