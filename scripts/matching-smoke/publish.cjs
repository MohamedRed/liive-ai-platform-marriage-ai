// Only synthetic, non-discoverable accounts in the dedicated local emulator project.
const assert = require('node:assert/strict');
const { randomUUID, createHash } = require('node:crypto');
const { createRequire } = require('node:module');
const { join } = require('node:path');
const backend = createRequire(join(__dirname, '../../functions-nodejs/package.json'));
const projectId = 'demo-jm-routing';
const topicId = 'profile-' + randomUUID();
const subscription = 'check-' + randomUUID();
const uid = 'member-' + randomUUID();

async function publish() {
  assert.equal(process.env.GCLOUD_PROJECT, projectId);
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8877');
  assert.equal(process.env.PUBSUB_EMULATOR_HOST, '127.0.0.1:8586');
  process.env.ADAPTIVE_REFRESH_LIVE = 'true';
  process.env.USER_PROFILE_UPDATED_PUBSUB_TOPIC = `projects/${projectId}/topics/${topicId}`;
  process.env.LIVEKIT_API_KEY = 'local-only';
  process.env.LIVEKIT_API_SECRET = randomUUID();
  process.env.LIVEKIT_WEBSOCKET_URL = 'wss://example.invalid';
  const { initializeApp } = backend('firebase-admin/app');
  initializeApp({ projectId });
  const db = backend('firebase-admin/firestore').getFirestore();
  const { PubSub } = backend('@google-cloud/pubsub');
  const bus = new PubSub({ projectId });
  const { initializeRegistration } = backend('./lib/domains/users/registration');
  const { startVoiceInterview, updateUserAnswers } = backend('./lib/domains/marriage');
  const events = backend('./lib/domains/marriage/matching-events');
  const { sandbox } = require('../registration-smoke/synthetic-identity.cjs');
  try {
    await initializeRegistration(db, { uid });
    const provider = sandbox(db);
    await provider.start(uid);
    await provider.finish(uid, 27);
    const auth = { uid, token: { email_verified: true } };
    const { sessionId } = await startVoiceInterview.run({ auth, data: { language: 'en' } });
    const question = 'What would you like to learn?';
    const questionId = 'L3_' + createHash('sha256').update(question.toLowerCase()).digest('hex');
    const data = {
      sessionId, source: 'voice', expectedRevision: null, confirmed: true, question, questionId,
      section: 'Learning', answer: 'Synthetic private answer', requestId: randomUUID(),
    };
    const save = () => updateUserAnswers.run({ auth, data });
    // No topic exists yet. The real publish fails after the answer transaction commits.
    const receipt = await save();
    const eventId = receipt.matchingEventId;
    const outbox = db.doc('MATCHING_EVENT_OUTBOX/' + eventId);
    const queue = db.doc('MATCHING_REFRESH_QUEUE/' + uid);
    const failed = (await outbox.get()).data();
    assert.equal(failed.status, 'publish_failed');
    assert.equal(failed.attempts, 1);
    assert.equal(failed.lastError, 'publish_failed');
    assert.equal((await queue.get()).get('requestId'), eventId);
    assert.equal((await save()).matchingEventId, eventId);
    assert.equal((await db.collection('QA_EDIT_LOGS').where('userId', '==', uid).get()).size, 1);
    assert.equal(JSON.stringify(failed).includes(data.answer), false);
    // Exercise migration of a legacy pending payload on the adaptive wire.
    const legacy = {
      ...failed, lastError: data.answer, transcript: question,
      payload: { ...failed.payload, draft: data.answer, triggering_qa: {
        ...failed.payload.triggering_qa, answer: data.answer, question, section: data.section, history: [data.answer],
      } },
    };
    const clean = row => {
      for (const text of [question, data.answer, data.section]) assert.ok(!JSON.stringify(row).includes(text));
      assert.ok(row.createdAt.isEqual(failed.createdAt));
    };
    await outbox.set(legacy);
    const stale = await outbox.get();
    assert.equal(await events.publishQueuedMatchingEvent(db, stale), 'failed');
    const retried = (await outbox.get()).data();
    clean(retried);
    assert.deepEqual(retried.payload, failed.payload);
    assert.equal(retried.attempts, 2);
    assert.equal(retried.lastError, 'publish_failed');
    assert.equal(await events.publishQueuedMatchingEvent(db, stale), 'skipped');
    assert.equal((await outbox.get()).get('attempts'), 2);

    // Exhausted or corrupt legacy rows must also lose private fields.
    for (const patch of [{ attempts: 5 }, { userId: 'other' }, { payload: { draft: data.answer } }]) {
      const bad = await outbox.parent.add({ ...legacy, ...patch });
      assert.equal(await events.publishQueuedMatchingEvent(db, await bad.get()), 'dead_letter');
      const stopped = (await bad.get()).data();
      assert.equal(stopped.status, 'dead_letter');
      clean(stopped);
      assert.equal(stopped.lastError, patch.attempts ? 'publish_attempts_exhausted' : 'invalid_event');
      if (patch.attempts) assert.deepEqual(stopped.payload, failed.payload);
      else assert.equal(stopped.payload, undefined);
    }
    await outbox.set(legacy);
    const [topic] = await bus.createTopic(topicId);
    await topic.createSubscription(subscription);
    await events.republishPendingMatchingEventsHandler();
    const delivered = (await outbox.get()).data();
    assert.equal(delivered.status, 'published');
    clean(delivered);
    assert.deepEqual(delivered.payload, failed.payload);
    assert.equal(await events.publishQueuedMatchingEvent(db, stale), 'skipped');
    const removed = await outbox.parent.add(legacy);
    const pending = await removed.get();
    await removed.delete();
    assert.equal(await events.publishQueuedMatchingEvent(db, pending), 'skipped');
    await events.markMatchingEventPublished(db, removed.id);
    await events.markMatchingEventPublishFailed(db, removed.id);
    assert.equal((await removed.get()).exists, false);
    assert.equal(delivered.lastError, undefined);
    assert.deepEqual(delivered.payload.triggering_qa, { qa_id: questionId, layer: 3 });
    await events.markMatchingEventPublishFailed(db, eventId);
    await events.markMatchingEventDeadLetter(db, eventId);
    assert.equal((await outbox.get()).get('status'), 'published');
    assert.equal((await queue.get()).get('requestId'), eventId);
    console.log(JSON.stringify({ uid, questionId, eventId, subscription, topicId }));
  } finally {
    await bus.close();
    await db.terminate();
  }
}
publish().catch(error => { console.error('Synthetic publish failed', error.code, error.stack?.split('\n').slice(-3)); process.exitCode = 1; });
