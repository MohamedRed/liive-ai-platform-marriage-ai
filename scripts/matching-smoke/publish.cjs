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
    await outbox.update({ 'payload.triggering_qa.answer': data.answer, 'payload.triggering_qa.question': question });
    const [topic] = await bus.createTopic(topicId);
    await topic.createSubscription(subscription);
    await events.republishPendingMatchingEventsHandler();
    const delivered = (await outbox.get()).data();
    assert.equal(delivered.status, 'published');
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
