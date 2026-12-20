const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { createRequire } = require('node:module');
const { join } = require('node:path');
const backend = createRequire(join(__dirname, '../../functions-nodejs/package.json'));
const { startVerification, processEvent, signedEvent } = backend('./lib/domains/identity-verification/sessions');
const Stripe = backend('stripe');

// The only provider here is an in-memory session store. Use the real SDK for
// signature verification, without calling Stripe or handling anyone's ID.
function sandbox(db) {
  const projects = new Map([
    ['demo-just-married', '127.0.0.1:8876'],
    ['demo-jm-routing', '127.0.0.1:8877'],
  ]);
  assert.ok(projects.has(db.projectId));
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, projects.get(db.projectId));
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

module.exports = { sandbox };
