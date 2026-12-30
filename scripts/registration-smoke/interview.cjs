const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { join } = require('node:path');
const { TokenVerifier } = require('../../functions-nodejs/node_modules/livekit-server-sdk');
const { checkInterviewIdentity, startVoiceInterview, updateUserAnswers, getMatchSummary, getUserQA, getReviewableAnswers } = require('../../functions-nodejs/lib/domains/marriage');

async function checkInterview(page, { db, calls }, uid, endpoint, headers) {
  const auth = { uid, token: { email_verified: true } };
  for (const data of [{}, { language: 'other' }, { language: 'en', uid }, { language: 'en', room: 'other' }]) {
    await assert.rejects(startVoiceInterview.run({ auth, data }));
  }
  const start = async () => {
    const response = page.waitForResponse(res => res.url().endsWith('/marriageFunctions-startVoiceInterview'));
    await page.getByText('Start test interview').click();
    const { result } = await (await response).json();
    const verifier = new TokenVerifier(process.env.LIVEKIT_API_KEY, process.env.LIVEKIT_API_SECRET);
    const claims = await verifier.verify(result.accessToken);
    assert.equal(claims.sub, uid);
    assert.equal(claims.video.room, result.room);
    assert.deepEqual(claims.video.canPublishSources, ['microphone']);
    assert.equal(claims.roomConfig.maxParticipants, 2);
    assert.deepEqual(claims.roomConfig.agents, [{
      agentName: 'just-married-interview', metadata: JSON.stringify({ uid, room: result.room, language: 'en' }),
    }]);
    assert.ok(!JSON.stringify(claims).includes(result.sessionId));
    await page.waitForFunction(() => window.interviewReady());
    assert.equal(await page.evaluate(([id, room]) => window.verifyInRoom(id, room), [randomUUID(), result.room]), 'false');
    assert.equal(await page.evaluate(id => window.verifyInRoom(id, 'different'), uid), 'false');
    assert.deepEqual(calls.splice(0), ['marriageFunctions-startVoiceInterview']);
  };
  await start();
  const fixture = JSON.parse(execFileSync('python3', [join(__dirname, 'voice_proposal.py')]));
  const session = db.doc('VOICE_INTERVIEWS/' + uid);
  const sessionId = (await session.get()).get('sessionId');
  const identityMethod = 'marriageFunctions-checkInterviewIdentity';
  const check = (data = {}, caller = auth) => checkInterviewIdentity.run({ auth: caller, data });
  const verify = () => page.evaluate(() => window.invoke('verify_identity', {}));
  assert.equal(await page.evaluate(() => window.invoke('verify_identity', {}, 'stranger')), 'false');
  assert.equal(await page.evaluate(() => window.invoke('verify_identity', { uid: 'other' })), 'false');
  assert.equal(await verify(), 'true');
  assert.deepEqual(calls.splice(0), [identityMethod]);
  assert.deepEqual(await check({ sessionId }), { verified: true });
  await assert.rejects(check({ sessionId, uid }), { code: 'invalid-argument' });
  await assert.rejects(check({}), { code: 'invalid-argument' });
  await assert.rejects(check({ sessionId }, { uid, token: {} }), { code: 'permission-denied' });
  await assert.rejects(check({ sessionId }, { uid, token: { firebase: { sign_in_provider: 'anonymous' } } }),
    { code: 'unauthenticated' });
  const profile = db.doc('QAS/' + uid);
  const queue = db.doc('MATCHING_REFRESH_QUEUE/' + uid);
  const logs = db.collection('QA_EDIT_LOGS').where('userId', '==', uid);
  const events = db.collection('MATCHING_EVENT_OUTBOX').where('userId', '==', uid);
  const original = (await queue.get()).get('requestId');
  const invoke = (draft, caller) => page.evaluate(([d, c]) =>
    window.invoke('review_interview_answer', d, c), [draft, caller]);
  const show = async draft => {
    await page.evaluate(d => {
      window.earlyReply = false;
      window.outcome = window.invoke('review_interview_answer', d).then(result => {
        window.earlyReply = true;
        return result;
      });
    }, draft);
    await page.waitForFunction(() => window.earlyReply || document.querySelector('dialog[open]'));
    assert.deepEqual(calls.splice(0), ['marriageFunctions-getReviewableAnswers']);
    assert.equal(await page.evaluate(() => window.earlyReply), false, 'Voice review closed before display');
    await page.getByRole('dialog').waitFor();
  };
  const result = () => page.evaluate(() => window.outcome);
  const unchanged = async () => {
    assert.deepEqual((await profile.get()).get('questions'), {});
    assert.equal((await logs.get()).size, 0);
    assert.equal((await events.get()).size, 0);
    assert.equal((await queue.get()).get('requestId'), original);
    assert.deepEqual(calls, []);
  };
  const save = data => updateUserAnswers.run({ auth, data });
  const payload = { ...fixture, sessionId, source: 'voice', expectedRevision: null, confirmed: true };
  for (const change of [{ confirmed: false }, { confirmed: undefined }, { sessionId: randomUUID() },
    { uid: randomUUID() }, { questionId: 'bad.path' }, { question: 'A different question?' }]) {
    await assert.rejects(save({ ...payload, ...change }));
  }
  assert.equal((await fetch(endpoint + session.path, { headers })).status, 403);
  assert.equal((await fetch(endpoint + profile.path, {
    method: 'PATCH', headers, body: JSON.stringify({ fields: { questions: { mapValue: { fields: {} } } } }),
  })).status, 403);
  assert.equal(await invoke(fixture, 'stranger'), 'unavailable');
  assert.equal(await invoke({ ...fixture, confirmed: true }), 'unavailable');
  await show({ ...fixture, requestId: randomUUID() });
  assert.equal(await invoke(fixture), 'unavailable');
  await page.getByRole('textbox').fill('Yes');
  await page.keyboard.press('Enter');
  await unchanged();
  await page.getByRole('button', { name: 'Discard' }).click();
  assert.equal(await result(), 'discarded');
  await show({ ...fixture, requestId: randomUUID() });
  await page.keyboard.press('Escape');
  assert.equal(await result(), 'discarded');
  await show({ ...fixture, requestId: randomUUID() });
  await page.evaluate(() => {
    const now = Date.now;
    try {
      Date.now = () => now() + 121000;
      document.querySelector('dialog footer button').click();
    } finally {
      Date.now = now;
    }
  });
  assert.equal(await result(), 'expired');
  await unchanged();
  await show({ ...fixture, requestId: randomUUID() });
  await page.evaluate(() => window.endInterview());
  assert.equal(await result(), 'discarded');
  assert.equal(await page.evaluate(() => window.voiceMethods()), 0);
  assert.equal(await page.evaluate(() => window.verifyAfterClose()), 'false');
  await unchanged();
  await start();
  await assert.rejects(check({ sessionId }), { code: 'failed-precondition' });
  await assert.rejects(save(payload));
  payload.sessionId = (await session.get()).get('sessionId');
  await show(fixture);
  const text = page.getByRole('textbox');
  for (const [width, lang] of [[1440, 'en'], [390, 'sv'], [360, 'ar'], [320, 'fr']]) {
    await page.setViewportSize({ width, height: 850 });
    await page.locator('dialog select').selectOption(lang);
    assert.ok(await page.locator('dialog').evaluate(el => el.scrollWidth <= el.clientWidth));
    if (process.env.CAPTURE_DIR) await page.screenshot({ path: process.env.CAPTURE_DIR + '/review-' + lang + '.png' });
  }
  await page.locator('dialog select').selectOption('en');
  await text.fill('   ');
  assert.ok(await page.getByText('Confirm and save').isDisabled());
  const answer = 'I would like to spend Sundays with family.';
  await text.fill(answer);
  await unchanged();
  await page.getByText('Confirm and save').click();
  assert.equal(await result(), 'saved');
  assert.deepEqual(calls.splice(0), ['marriageFunctions-updateUserAnswers']);
  assert.equal(await invoke(fixture), 'unavailable');
  const stored = (await profile.get()).get('questions')[fixture.questionId];
  assert.equal(stored.answer, answer);
  assert.equal(stored.revision, fixture.requestId);
  assert.equal(stored.layer, 3);
  assert.ok(stored.confirmedAt);
  assert.notEqual((await queue.get()).get('requestId'), original);
  const history = await page.evaluate(() => window.invoke('interview_profile', {}));
  assert.equal(JSON.parse(history)[0].answer, answer);
  assert.equal(await page.evaluate(() => window.invoke('interview_profile', {}, 'stranger')), 'unavailable');
  assert.deepEqual(calls.splice(0), ['marriageFunctions-getReviewableAnswers']);
  const read = (data = {}, caller = auth) => getReviewableAnswers.run({ auth: caller, data });
  assert.deepEqual(await read(), { answers: [{ questionId: fixture.questionId, question: stored.question,
    answer, revision: stored.revision }] });
  const webProfile = (data = {}, caller = auth) => getUserQA.run({ auth: caller, data });
  await assert.rejects(webProfile({ uid }), { code: 'invalid-argument' });
  await assert.rejects(webProfile({}, { uid, token: {} }), { code: 'permission-denied' });
  await assert.rejects(webProfile({}, { uid, token: { firebase: { sign_in_provider: 'anonymous' } } }),
    { code: 'unauthenticated' });
  assert.equal((await fetch(endpoint + profile.path, { headers })).status, 403);
  const marker = db.doc('ANSWER_REVISIONS/' + uid);
  assert.deepEqual(Object.keys((await marker.get()).data()), ['updatedAt']);
  const projected = await webProfile();
  assert.deepEqual(projected, { userId: uid, questions: { [fixture.questionId]: {
    question: stored.question, section: stored.section, answer, revision: stored.revision,
    createdAt: { seconds: stored.createdAt.seconds },
  } } });
  const evidence = db.doc('ID_VERIFICATIONS/' + uid);
  const originalProof = (await evidence.get()).data();
  try {
    await evidence.update({ 'ageProof.checkedAt': new Date(0) });
    await assert.rejects(webProfile(), { code: 'permission-denied' });
    await assert.rejects(read(), { code: 'permission-denied' });
    await evidence.set(originalProof);
    await profile.update({ userId: randomUUID() });
    await assert.rejects(webProfile(), { code: 'failed-precondition' });
    await assert.rejects(read(), { code: 'failed-precondition' });
  } finally {
    await profile.update({ userId: uid });
    await evidence.set(originalProof);
  }
  const voiceRead = () => read({ sessionId: payload.sessionId });
  const context = await voiceRead();
  assert.equal(context.answers[0].section, fixture.section);
  assert.deepEqual(JSON.parse(context.profile), [
    { id: fixture.questionId, question: stored.question, section: fixture.section, answer },
  ]);
  assert.equal(history, context.profile);
  assert.ok(Buffer.byteLength(context.profile) <= 14000);
  await assert.rejects(read({ sessionId }), { code: 'failed-precondition' });
  const originalQuestions = (await profile.get()).get('questions');
  const extras = {
    alteredSource: { ...stored, source: 'other', answer: 'Excluded' },
    badTime: { ...stored, confirmedAt: true, answer: 'Excluded' },
    invalidLayer: { ...stored, layer: 6, answer: 'Excluded' },
    blank: { ...stored, answer: ' ' },
    long: { ...stored, answer: '𝕒'.repeat(1001) },
    legacy: { question: 'Old?', answer: 'Excluded', section: 'family', layer: 3 },
    missingConfirmation: { question: 'Other?', answer: 'Excluded', section: 'family', layer: 3, revision: randomUUID() } };
  for (let i = 0; i < 6; i++) {
    extras['z' + i] = { ...stored, revision: randomUUID(), answer: 'ب'.repeat(2000) };
  }
  try {
    await profile.update({ questions: { ...originalQuestions, ...extras } });
    const projected = await voiceRead();
    const bounded = projected.profile;
    assert.ok(projected.answers.some(row => row.questionId === 'legacy'));
    assert.equal((await getMatchSummary.run({ auth, data: {} })).answered, 7);
    assert.ok(JSON.parse(bounded).every(row => row.id === fixture.questionId || /^z[0-5]$/.test(row.id)));
    assert.ok(Buffer.byteLength(bounded) <= 14000);
    assert.ok(!bounded.includes('Excluded'));
    assert.equal(JSON.parse(bounded).filter(item => item.id.startsWith('z')).length, 3);
  } finally {
    await profile.update({ questions: originalQuestions });
  }
  await assert.rejects(read({ uid }), { code: 'invalid-argument' });
  await assert.rejects(read({}, { uid, token: {} }), { code: 'permission-denied' });
  await assert.rejects(read({}, { uid, token: { email_verified: true, firebase: { sign_in_provider: 'anonymous' } } }),
    { code: 'unauthenticated' });
  const retry = { ...payload, answer };
  const repeated = await save(retry);
  assert.equal(repeated.revision, fixture.requestId);
  await assert.rejects(save(payload));
  await assert.rejects(save({ ...payload, requestId: randomUUID() }));
  assert.equal((await logs.get()).size, 1);
  assert.equal((await events.get()).size, 1);
  for (const entry of [(await logs.get()).docs[0], (await events.get()).docs[0], await session.get()]) {
    for (const value of [fixture.answer, answer]) assert.equal(JSON.stringify(entry.data()).includes(value), false);
  }
  const update = { source: 'profile', requestId: randomUUID(), questionId: fixture.questionId,
    answer: 'Weekends with family.', expectedRevision: stored.revision, confirmed: true };
  const receipt = await save(update);
  const changedAt = (await marker.get()).updateTime;
  assert.deepEqual(await save(update), receipt);
  assert.ok(changedAt.isEqual((await marker.get()).updateTime));
  await assert.rejects(save({ ...update, requestId: randomUUID() }), { code: 'aborted' });
  assert.equal((await read()).answers[0].revision, update.requestId);
  await assert.rejects(save({ ...retry, requestId: randomUUID(), expectedRevision: stored.revision }));
  assert.equal((await profile.get()).get('questions')[fixture.questionId].answer, update.answer);
  await session.update({ expiresAt: new Date(0) });
  assert.equal(await verify(), 'false');
  assert.deepEqual(calls.splice(0), [identityMethod]);
  await assert.rejects(voiceRead(), { code: 'failed-precondition' });
  assert.equal(await page.evaluate(() => window.invoke('interview_profile', {})), 'unavailable');
  assert.equal(await invoke({ ...fixture, requestId: randomUUID() }), 'unavailable');
  assert.deepEqual(calls.splice(0), Array(2).fill('marriageFunctions-getReviewableAnswers'));
  assert.equal(await page.getByRole('dialog').count(), 0);
  await assert.rejects(save({ ...retry, requestId: randomUUID(), expectedRevision: update.requestId }));
  assert.equal((await logs.get()).size, 2);
  assert.equal((await events.get()).size, 2);
  console.log('Voice draft, dismissal, disconnect, explicit edited confirmation, retry and stale edits passed.');
}

module.exports = { checkInterview };
