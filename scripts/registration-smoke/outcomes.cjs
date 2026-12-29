const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { bindCheckout, day, deadline, settle, searchRef } = require('../../functions-nodejs/lib/domains/outcomes/ledger');
const { reconcile } = require('../../functions-nodejs/lib/domains/outcomes/reconcile');
const { fixture } = require('../../functions-nodejs/lib/domains/outcomes/stripe-fixture');
const { introduction, record, withdrawFeedback } = require('../../functions-nodejs/lib/domains/outcomes/milestones');

const id = () => randomUUID().replaceAll('-', '');
const paidAt = Date.UTC(2023, 7, 31, 14, 15, 16);
const due = deadline(paidAt);
const confirm = { type: 'confirmedMarriage', confirm: true };
const intro = { type: 'introduced' };

async function paidSearch(db, owner) {
  const search = id();
  const payment = { id: 'pi_' + id(), livemode: false, amount_received: 10000, currency: 'eur',
    status: 'succeeded', metadata: { search } };
  const session = { id: 'cs_test_' + id(), livemode: false, mode: 'payment', client_reference_id: search,
    amount_total: 10000, currency: 'eur', payment_status: 'paid', payment_intent: payment.id };
  const event = { type: 'payment_intent.succeeded', livemode: false, created: paidAt / 1000, data: { object: payment } };
  const refunds = new Map();
  const stripe = fixture((method, path, params, key) => {
    if (path === '/v1/checkout/sessions') return session;
    if (method === 'GET') return { data: [...refunds.values()], has_more: false };
    if (!refunds.has(key)) refunds.set(key, {
      id: 're_' + id(), amount: Number(params.get('amount')), currency: 'eur',
      payment_intent: params.get('payment_intent'), status: 'succeeded', metadata: { search },
    });
    return refunds.get(key);
  });
  const checkout = await stripe.checkout(search);
  await assert.rejects(bindCheckout(db, owner, search, { ...checkout, livemode: true }));
  await bindCheckout(db, owner, search, checkout);
  await assert.rejects(bindCheckout(db, id(), search, checkout));
  for (const change of [{ amount_received: 9999 }, { currency: 'sek' }, { metadata: { search: id() } },
    { livemode: true }, { status: 'processing' }]) {
    await assert.rejects(settle(db, search, session, { ...event, data: { object: { ...payment, ...change } } }));
  }
  const replay = () => settle(db, search, session, event);
  await Promise.all([replay(), replay()]);
  return { search, refunds, replay, port: stripe.port,
    run: (now, port = stripe.port) => reconcile(db, search, now, port) };
}

async function checkOutcomes(db, actor, other, revision, wali) {
  const a = { actor, other, revision };
  const b = { actor: other, other: actor, revision };
  const first = await paidSearch(db, actor);
  const second = await paidSearch(db, actor);
  const third = await paidSearch(db, other);
  const wrong = await paidSearch(db, wali);
  const submit = (who, event, search, at = paidAt + 10) => record(db, who, event, at, search);
  await assert.rejects(submit(a, intro, wrong.search));
  await assert.rejects(submit(a, intro, first.search, paidAt - 1));
  await assert.rejects(submit({ ...a, actor: wali }, intro, first.search));
  await assert.rejects(submit({ ...a, revision: '0'.repeat(64) }, intro, first.search));
  await assert.rejects(submit(a, confirm, first.search));
  for (const search of [undefined, first.search, second.search, third.search]) {
    await Promise.all([submit(a, intro, search), submit(b, intro, search)]);
  }
  const free = introduction(db, a);
  const freeState = async key => (await free.get()).get(key);
  await assert.rejects(submit(a, { type: 'progressed' }));
  await submit(a, { type: 'met' });
  assert.equal(await freeState('metAt'), undefined);
  await submit(b, { type: 'met' });
  assert.ok(await freeState('metAt'));
  await submit(a, { type: 'progressed' });
  await submit(b, { type: 'progressed' });
  assert.ok(await freeState('progressedAt'));
  assert.equal(await freeState('confirmedMarriageAt'), undefined);

  const feedback = { type: 'feedback', helpful: true };
  await assert.rejects(submit(a, feedback));
  const share = () => submit(a, { ...feedback, consent: 'feedback-v1' });
  await share();
  const where = db.collection('SANDBOX_FEEDBACK').where('actor', '==', actor);
  assert.equal((await where.get()).size, 1);
  await withdrawFeedback(db, a);
  assert.equal((await where.get()).size, 0);
  await assert.rejects(share());

  await assert.rejects(submit(a, { type: 'confirmedMarriage', confirm: false }, first.search));
  await submit(a, confirm, first.search);
  await submit(a, confirm, first.search);
  await submit(b, confirm, second.search);
  await submit(b, confirm);
  assert.equal(await freeState('confirmedMarriageAt'), undefined);
  assert.equal(await first.run(due), 'waiting');
  assert.equal(await second.run(due), 'waiting');
  await submit(a, confirm, second.search, due + 1);
  await Promise.all([submit(a, confirm, third.search, due), submit(b, confirm, third.search, due)]);
  assert.equal(await third.run(due + 1), 'confirmed');
  assert.equal(third.refunds.size, 0);
  assert.equal((await searchRef(db, first.search).get()).get('state'), 'paid');

  // The refund succeeds but the acknowledgement is lost.
  await assert.rejects(first.run(due + 1, {
    ...first.port, request: async (...args) => { await first.port.request(...args); throw new Error('Lost reply'); },
  }), /Lost reply/);
  await first.replay();
  assert.equal(await first.run(due + 2 * day), 'refunded');
  assert.equal(await first.run(due + 3 * day), 'refunded');
  assert.equal(first.refunds.size, 1);
  const race = () => second.run(due + 1);
  assert.deepEqual(await Promise.all([race(), race()]), ['refunded', 'refunded']);
  assert.equal(second.refunds.size, 1);

  await assert.rejects(wrong.run(due + 1, { ...wrong.port, request: async () => { throw new Error('Unavailable'); } }));
  assert.equal(await wrong.run(due + day), 'review');
  assert.equal(wrong.refunds.size, 0);
  const pending = await paidSearch(db, actor);
  const delayed = (status, amount) => ({
    ...pending.port, find: async () => [{ id: 're_1', status, amount, currency: 'eur',
      payment_intent: (await searchRef(db, pending.search).get()).get('intent'), metadata: { search: pending.search } }],
  });
  await assert.rejects(pending.run(due + 1, delayed('succeeded', 1)));
  assert.equal(await pending.run(due + 1, delayed('pending', 10000)), 'pending');
  assert.equal(await pending.run(due + 2, delayed('succeeded', 10000)), 'refunded');
  assert.equal(pending.refunds.size, 0);
  console.log('Outcome separation, feedback withdrawal, exact deadline and one refund per search passed.');
  return () => assert.rejects(submit(a, confirm));
}

module.exports = { checkOutcomes };
