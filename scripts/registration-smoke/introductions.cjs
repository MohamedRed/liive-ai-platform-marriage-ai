const assert = require('node:assert/strict');
const { raceRequests } = require('./concurrent.cjs');
const { randomUUID } = require('node:crypto');
const api = require('../../functions-nodejs/lib/domains/marriage');
const { deliverMatchAcceptanceNotification } = require('../../functions-nodejs/lib/domains/marriage/match-notifications');

const invoke = (method, uid, data = {}, token = { email_verified: true }) =>
  api[method].run({ auth: { uid, token }, data });
const contactDenied = (name, uid, data = {}) =>
  assert.rejects(invoke(name, uid, data, {}), { code: 'permission-denied' });
const overview = uid => invoke('getMatchOverview', uid);
const reviews = uid => invoke('getWaliReviews', uid);
const denied = action => assert.rejects(action, { code: 'failed-precondition' });

async function introductions(db, a, b, wa, wb, probe) {
  assert.equal(db.projectId, 'demo-just-married');
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  for (const name of ['getMatchOverview', 'getMatchSummary', 'getWaliReviews', 'getSupervisedChatMessages',
    'reviewIntroduction', 'acceptMatch', 'sendSupervisedChatMessage',
    'blockMarriageUser', 'blockAndReportMarriageUser', 'reportMarriageUser']) {
    const auth = { uid: a, token: { firebase: { sign_in_provider: 'anonymous' } } };
    await assert.rejects(api[name].run({ auth, data: {} }), { code: 'unauthenticated' });
  }
  for (const name of ['getMatchOverview', 'getMatchSummary', 'getWaliReviews']) {
    await contactDenied(name, a);
    await assert.rejects(invoke(name, a, { uid: b }), { code: 'invalid-argument' });
  }
  const [row] = await overview(a);
  const phone = { firebase: { sign_in_provider: 'phone' }, phone_number: '+12025550123' };
  assert.deepEqual(await invoke('getMatchOverview', a, {}, phone), [row]);
  assert.ok(row && row.id === b && !row.accepted && !row.introduced);
  assert.equal(row.revision, (await overview(b))[0].revision);
  assert.deepEqual(Object.keys(row).sort(), ['accepted', 'compatibility', 'id', 'introduced', 'revision']);
  const accept = (uid, other) => invoke('acceptMatch', uid, { matchedUserId: other, revision: row.revision });
  const review = (wali, userId, matchedUserId, approve = true) =>
    invoke('reviewIntroduction', wali, { userId, matchedUserId, revision: row.revision, approve });
  const message = { revision: row.revision, matchedUserId: b, message: 'A fictional message', idempotencyKey: randomUUID() };
  const send = () => invoke('sendSupervisedChatMessage', a, message);
  const read = (uid, userId = uid) => invoke('getSupervisedChatMessages', uid, { userId, matchedUserId: b, revision: row.revision });
  const notifications = db.collection('MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX').where('revision', '==', row.revision);
  await denied(invoke('acceptMatch', a, { matchedUserId: b, revision: '0'.repeat(64) }));
  await denied(send());
  await denied(invoke('unmatch', a, { matchedUserId: b, revision: row.revision }));
  await denied(invoke('declineMatch', a, { matchedUserId: b, revision: '0'.repeat(64) }));
  await contactDenied('acceptMatch', a, { matchedUserId: b, revision: row.revision });
  assert.equal((await overview(a))[0].accepted, false);
  const audit = db.collection('AUDIT_LOGS').where('actorUserId', '==', a);
  const acceptances = async () => (await audit.get()).docs.filter(item => item.get('type') === 'match_acceptance').length;
  const previousCount = await acceptances();
  await raceRequests('Proposal acceptance', [accept(a, b), accept(a, b)]);
  assert.equal(await acceptances(), previousCount + 1);
  assert.equal((await notifications.get()).size, 0);
  assert.deepEqual(await reviews(wa), []);
  await denied(review(wa, a, b));
  probe('refresh');
  assert.equal((await overview(a))[0].accepted, true);
  await accept(b, a);
  await accept(b, a);
  const pending = await notifications.get();
  assert.equal(pending.size, 2);
  const [delivery, staleDelivery] = pending.docs;
  const { updateUserSettings } = require('../../functions-nodejs/lib/domains/users');
  const recipient = delivery.get('waliId');
  const auth = { uid: recipient, token: { email_verified: true } };
  const enable = enabled => updateUserSettings.run({ auth, data: { notification: { preferences: { enabled } } } });
  const device = uid => api.registerNotificationDevice.run({
    auth: { ...auth, uid }, data: { fcmToken: 'fixture-' + uid, platform: 'ios' },
  });
  await contactDenied('registerNotificationDevice', recipient, { fcmToken: 'unverified' });
  await assert.rejects(updateUserSettings.run({ auth, data: { notification: { fcmToken: 'direct' } } }),
    { code: 'invalid-argument' });
  await assert.rejects(updateUserSettings.run({ auth: { uid: recipient, token: {
    firebase: { sign_in_provider: 'anonymous' },
  } }, data: { notification: { preferences: { enabled: true } } } }), { code: 'unauthenticated' });
  await enable(false);
  await device(recipient);
  const suppressed = delivery.ref.parent.doc();
  await suppressed.create(delivery.data());
  try {
    let attempted = false;
    const result = await deliverMatchAcceptanceNotification(db, {
      send: async () => { attempted = true; return 'unexpected'; },
    }, await suppressed.get());
    assert.equal(result, 'skipped');
    assert.equal(attempted, false);
  } finally {
    await suppressed.delete();
  }
  await enable(true);
  await device(staleDelivery.get('waliId'));
  const collision = db.collection('USER_SETTINGS').doc();
  const duplicate = delivery.ref.parent.doc();
  await collision.create({ userId: collision.id, notification: { fcmToken: 'fixture-' + recipient } });
  await duplicate.create(delivery.data());
  const sends = [];
  try {
    const blocked = await deliverMatchAcceptanceNotification(db, {
      send: async payload => { sends.push(payload); return 'unexpected'; },
    }, await duplicate.get());
    assert.equal(blocked, 'skipped');
    assert.equal(sends.length, 0);
  } finally {
    await Promise.all([collision.delete(), duplicate.delete()]);
  }
  const deliver = () => deliverMatchAcceptanceNotification(db, {
    send: async payload => { sends.push(payload); return 'local-receipt'; },
  }, delivery);
  assert.deepEqual((await raceRequests('Wali notification delivery', [deliver(), deliver()])).sort(), ['sent', 'skipped']);
  assert.equal(await deliver(), 'skipped');
  assert.equal((await delivery.ref.get()).get('status'), 'sent');
  assert.equal(sends.length, 1);
  assert.equal(sends[0].token, 'fixture-' + recipient);
  assert.deepEqual(sends[0].data, { type: 'account_update' });
  assert.equal((await reviews(wa))[0].revision, row.revision);
  assert.equal((await reviews(wb))[0].matchedUserId, a);
  await contactDenied('getWaliReviews', wa);
  await contactDenied('reviewIntroduction', wa, { userId: a, matchedUserId: b, revision: row.revision, approve: true });
  assert.equal((await reviews(wa))[0].approved, false);
  await denied(review(wa, b, a));
  await denied(review(a, a, b));
  await denied(send());
  await review(wa, a, b);
  await review(wa, a, b);
  await denied(send());
  assert.equal((await reviews(wa))[0].introduced, false);
  await denied(read(a));
  probe('deny', b, row.revision);
  const { record } = require('../../functions-nodejs/lib/domains/outcomes/milestones');
  await denied(record(db, { actor: a, other: b, revision: row.revision }, { type: 'introduced' }, Date.now()));
  await review(wb, b, a);
  probe('admit', b, row.revision);
  const decision = (await db.collection('MATCH_DECISIONS').where('revision', '==', row.revision).get()).docs[0];
  for (const patch of [{ acceptedBy: a + b }, { approvedBy: wa + wb }, { approvedBy: [wa, wa, wb] },
    { notify: [wa] }, { notify: [a, a] }, { members: a + b }, { walis: [wa, randomUUID()] }]) {
    await decision.ref.set({ ...decision.data(), ...patch });
    if (patch.notify) probe('deny', b, row.revision);
    assert.deepEqual(await overview(a), []);
    assert.deepEqual(await reviews(wa), []);
    await denied(send());
    await denied(review(wb, b, a));
    await denied(read(a));
  }
  await decision.ref.set(decision.data());
  assert.equal((await reviews(wa))[0].introduced, true);
  assert.equal((await reviews(wb))[0].introduced, true);
  assert.equal((await overview(a))[0].introduced, true);
  await db.doc('MATCHES/' + a).set({ matches: [] });
  assert.deepEqual(await overview(a), [{ ...row, compatibility: null, accepted: true, introduced: true }]);
  assert.equal((await invoke('getMatchSummary', a)).compatibility, null);
  probe('refresh');
  const old = "0".repeat(64);
  await denied(invoke('sendSupervisedChatMessage', a, { ...message, revision: old }));
  await denied(invoke('getSupervisedChatMessages', a, { matchedUserId: b, revision: old }));
  await denied(invoke('sendSupervisedChatMessage', wa, message));
  await assert.rejects(invoke('sendSupervisedChatMessage', wa, { ...message, userId: a }), { code: 'invalid-argument' });
  await contactDenied('sendSupervisedChatMessage', a, message);
  assert.deepEqual((await read(a)).messages, []);
  const [receipt, concurrent] = await raceRequests('Supervised message', [send(), send()]);
  assert.deepEqual(receipt, concurrent);
  assert.deepEqual(await send(), receipt);
  const sendsLogged = (await audit.get()).docs.filter(item =>
    item.get('type') === 'supervised_chat_message_sent' && item.get('messageId') === receipt.messageId);
  assert.equal(sendsLogged.length, 1);
  await assert.rejects(invoke('sendSupervisedChatMessage', a, { ...message, message: 'different' }),
    { code: 'already-exists' });
  const own = { id: receipt.messageId, fromParticipant: true, body: message.message };
  for (const uid of [a, wa]) {
    const data = { userId: a, matchedUserId: b, revision: row.revision };
    await contactDenied('getSupervisedChatMessages', uid, data);
    assert.deepEqual((await invoke('getSupervisedChatMessages', uid, data, phone)).messages, [own]);
  }
  assert.deepEqual((await read(wa, a)).messages, [own]);
  for (const uid of [b, wb]) {
    const opposite = await invoke('getSupervisedChatMessages', uid, { revision: row.revision, userId: b, matchedUserId: a });
    assert.deepEqual(opposite.messages, [{ ...own, fromParticipant: false }]);
  }
  assert.equal((await read(a)).messages[0].body, message.message);
  await denied(read(randomUUID(), a));
  await denied(read(wb, a));
  const outcomeDenied = await require('./outcomes.cjs').checkOutcomes(db, a, b, row.revision, wa);
  const assertStale = async () => {
    await outcomeDenied();
    probe('deny', b, row.revision);
    await denied(send());
    await denied(read(a));
    assert.deepEqual(await overview(a), []);
    assert.deepEqual(await overview(b), []);
    await denied(accept(b, a));
    await denied(invoke('declineMatch', a, { matchedUserId: b, revision: row.revision }));
    await denied(review(wb, b, a));
    const doc = staleDelivery;
    let sent = false;
    const result = await deliverMatchAcceptanceNotification(db, { send: async () => { sent = true; } }, doc);
    assert.equal(sent, false);
    assert.equal(result, 'skipped');
    console.log('Durable mutual decisions, independent approvals, chat and delivery suppression passed.');
  };
  return { assertStale, revision: row.revision };
}

module.exports = { introductions, invoke, overview };
