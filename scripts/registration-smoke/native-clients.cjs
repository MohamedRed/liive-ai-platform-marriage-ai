const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { createRequire } = require('node:module');
const { join } = require('node:path');
const { createInterface } = require('node:readline');

const project = 'demo-just-married';
const origin = 'https://us-central1-' + project + '.cloudfunctions.net/';
const signIn = 'identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=offline-test-public-key';
const out = process.env.JM_CLIENT_OUT;
const backend = createRequire(join(__dirname, '../../functions-nodejs/package.json'));
const allowed = new Set([
  'livekitToken',
  'identityVerificationFunctions-getIdentityStatus', 'marriageFunctions-getReviewAlerts',
  'marriageFunctions-getMatchSummary', 'marriageFunctions-getMatchOverview', 'marriageFunctions-getWaliReviews',
  'marriageFunctions-blockAndReportMarriageUser',
  'marriageFunctions-reviewIntroduction', 'marriageFunctions-acceptMatch', 'marriageFunctions-unmatch',
  'marriageFunctions-getSupervisedChatMessages', 'marriageFunctions-sendSupervisedChatMessage',
  'marriageFunctions-startVoiceInterview', 'marriageFunctions-checkInterviewIdentity',
  'marriageFunctions-manageWali', 'marriageFunctions-getReviewableAnswers', 'marriageFunctions-updateUserAnswers',
  'userFunctions-getPartnerPreferences', 'userFunctions-setPartnerPreferences',
  'userFunctions-getNetworkParticipation', 'userFunctions-setNetworkParticipation',
]);

function launch(platform, role) {
  const options = { stdio: ['pipe', 'pipe', 'pipe'], timeout: 90000 };
  if (platform === 'Android') {
    return spawn('java', ['-cp', process.env.JM_CLIENT_CLASSES, 'com.justmarriage.app.EmulatorClientKt', role], options);
  }
  const ios = [out + '/ios', out + '/demo.bundle', role];
  const image = process.env.JM_SWIFT_IMAGE;
  if (!image) return spawn(ios[0], ios.slice(1), options);
  return spawn('docker', ['run', '--rm', '--pull', 'never', '--network', 'none', '-i', '--user',
    process.getuid() + ':' + process.getgid(), '-e', 'HOME=/tmp', '-v', out + ':' + out + ':ro', image, ...ios], options);
}

function coordinate(revoke) {
  const steps = ['opened', 'written', 'updated', 'revoke', 'done'];
  let waiting;
  return async step => {
    assert.equal(step, steps[0]);
    if (!waiting) return new Promise(resolve => { waiting = resolve; });
    if (step === 'revoke') await revoke();
    steps.shift();
    waiting({ ok: true });
    waiting = undefined;
    return { ok: true };
  };
}

async function dispatch({ url, auth, body }, fixture) {
  const { user, functions, failures } = fixture;
  if (url === 'https://' + signIn) {
    assert.ok(!auth && body.email === user.email && body.password === user.password && body.returnSecureToken === true);
    const response = await fetch('http://127.0.0.1:9198/' + signIn, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), redirect: 'error',
    });
    assert.equal(response.status, 200);
    const signed = await response.json();
    assert.ok(signed.localId === user.uid && signed.idToken);
    return { status: 200, body: signed };
  }
  assert.ok(url.startsWith(origin) && allowed.has(url.slice(origin.length)));
  assert.ok(auth.startsWith('Bearer '));
  assert.deepEqual(Object.keys(body), ['data']);
  const token = await fixture.auth.verifyIdToken(auth.slice(7));
  assert.ok(token.uid === user.uid && token.email_verified);
  if (url === origin + 'livekitToken') {
    const reply = await fixture.video({ auth, body });
    if (reply.status === 200) {
      assert.ok(!fixture.grants.has(user.uid));
      const { seat, room } = reply.body.result;
      fixture.grants.set(user.uid, { seat, room });
    } else {
      assert.equal(reply.status, 400);
      assert.equal(reply.body.error.status, 'FAILED_PRECONDITION');
      failures.push('livekitToken/failed-precondition');
    }
    return reply;
  }
  const [group, method] = url.slice(origin.length).split('-');
  try {
    const result = await functions[group][method].run({ data: body.data, auth: { uid: user.uid, token } });
    return { status: 200, body: { result } };
  } catch (error) {
    assert.ok(['aborted', 'permission-denied', 'failed-precondition'].includes(error.code));
    failures.push(method + '/' + error.code);
    return { status: { aborted: 409, 'permission-denied': 403, 'failed-precondition': 400 }[error.code], body: {} };
  }
}

async function serve(child, platform, fixture, synchronize) {
  const result = new Promise(resolve => {
    child.on('error', () => resolve(-1));
    child.on('close', resolve);
  });
  child.stdin.on('error', () => child.kill());
  let location = '';
  child.stderr.on('data', data => {
    location ||= data.toString().match(/Emulator(?:Client|Introductions)\.(?:kt|swift):\d+/)?.[0] ?? '';
  });
  const lines = createInterface({ input: child.stdout });
  child.stdin.write(fixture.user.email + '\n' + fixture.user.password + '\n');
  let last = 'launch';
  try {
    for await (const line of lines) {
      const request = JSON.parse(line);
      if (request.step) last = request.step;
      if (request.url?.startsWith(origin)) {
        const name = request.url.slice(origin.length);
        if (allowed.has(name)) last = name;
      }
      const reply = request.step ? await synchronize(request.step, request.code) : await dispatch(request, fixture);
      child.stdin.write(JSON.stringify(reply) + '\n');
    }
    assert.equal(await result, 0);
    assert.equal(last, 'done');
  } catch (error) {
    const line = error.stack?.match(/native-clients.cjs:\d+/)?.[0] ?? '';
    console.error(platform, 'failed at', last, location, line);
    throw error;
  }
}

async function exercise(fixture, first) {
  const { account } = require('./wali.cjs');
  const user = await account(fixture);
  const { db, provider } = fixture;
  await provider.start(user.uid);
  const verification = await provider.finish(user.uid, 29);
  const qa = db.doc('QAS/' + user.uid);
  await qa.update({ questions: { weekend: { question: 'What are your weekend plans?',
    section: 'Family', answer: 'Reading.', layer: 3, createdAt: new Date() } } });
  const synchronize = coordinate(() => provider.deliver(verification, 'redacted'));
  const failures = [];
  const pair = ['iOS', 'Android'].map(name => [name, launch(name, name === first ? 'first' : 'second')]);
  try {
    await Promise.all(pair.map(([name, child]) => serve(child, name, { ...fixture, user, failures }, synchronize)));
  } finally {
    for (const [, child] of pair) child.kill();
  }
  const denials = ['getReviewableAnswers/permission-denied', 'updateUserAnswers/permission-denied'];
  assert.deepEqual(failures.sort(), ['updateUserAnswers/aborted', 'setPartnerPreferences/aborted',
    'checkInterviewIdentity/failed-precondition', 'getReviewableAnswers/failed-precondition',
    'updateUserAnswers/failed-precondition', 'setNetworkParticipation/aborted', ...denials, ...denials].sort());
  const profile = (await db.doc('USER_INFO/' + user.uid).get()).data();
  assert.equal(profile.matching.enabled, false);
  assert.deepEqual(profile.preferences.ageRange, { min: 23, max: 35 });
  assert.deepEqual(profile.preferences.geography,
    { home: 'stockholm', maxDistanceKm: 64, relocateTo: [], acceptIncoming: false });
  assert.equal((await qa.get()).get('questions.weekend.answer'), 'زيارة المكتبة.');
  const records = name => db.collection(name).where('userId', '==', user.uid).get();
  const logs = await records('QA_EDIT_LOGS');
  const events = await records('MATCHING_EVENT_OUTBOX');
  assert.equal(events.size, 2);
  assert.equal(logs.size, 2);
  assert.deepEqual(logs.docs.map(row => row.get('source')).sort(), ['profile', 'voice']);
  assert.deepEqual(events.docs.map(row => row.id).sort(), logs.docs.map(row => row.get('matchingEventId')).sort());
  for (const row of events.docs) {
    assert.doesNotMatch(JSON.stringify(row.data()), /promenad|المكتبة|weekend plans|Obsolete|Late edit|Unconfirmed speech|Replaced session/);
  }
  console.log(first + ' first. Voice session replacement, shared edits, retries, withdrawal, event privacy and revocation passed.');
}

async function outsider(fixture) {
  const user = await require('./wali.cjs').account(fixture);
  await fixture.provider.start(user.uid);
  await fixture.provider.finish(user.uid, 31);
  const body = { email: user.email, password: user.password, returnSecureToken: true };
  const signed = await dispatch({ url: 'https://' + signIn, body }, { ...fixture, user });
  return async revision => {
    const reply = await fixture.video({ auth: 'Bearer ' + signed.body.idToken, body: { data: { revision } } });
    assert.equal(reply.status, 400);
    assert.equal(reply.body.error.status, 'FAILED_PRECONDITION');
  };
}

async function unverifiedContact(fixture, users, revision) {
  for (const [user, method] of [[users.memberA, 'getMatchOverview'], [users.waliA, 'getWaliReviews']]) {
    const body = { email: user.email, password: user.password, returnSecureToken: true };
    await fixture.auth.updateUser(user.uid, { emailVerified: false });
    let signed;
    try {
      signed = await dispatch({ url: 'https://' + signIn, body }, { ...fixture, user });
    } finally {
      await fixture.auth.updateUser(user.uid, { emailVerified: true });
    }
    const token = await fixture.auth.verifyIdToken(signed.body.idToken);
    assert.ok(token.uid === user.uid && token.email_verified === false);
    await assert.rejects(fixture.functions.marriageFunctions[method].run({
      auth: { uid: user.uid, token }, data: {},
    }), { code: 'permission-denied' });
    const reply = await fixture.video({ auth: 'Bearer ' + signed.body.idToken, body: { data: { revision } } });
    assert.equal(reply.status, 403);
    assert.equal(reply.body.error.status, 'PERMISSION_DENIED');
    assert.ok(!reply.body.result);
  }
}

async function withVideo(check) {
  const py = spawn('python3', ['-u', join(__dirname, 'native_video.py')], { stdio: ['pipe', 'pipe', 'pipe'] });
  const status = new Promise(resolve => {
    py.once('error', () => resolve(-1));
    py.once('close', resolve);
  });
  py.stdin.on('error', () => py.kill());
  let location = '';
  py.stderr.on('data', data => {
    const line = data.toString().match(/native_video\.py", line (\d+)/g)?.at(-1);
    if (line) location = line;
  });
  const lines = createInterface({ input: py.stdout })[Symbol.asyncIterator]();
  let index = 0;
  // The callable runs serially. Each request consumes the corresponding line in write order.
  async function video({ auth, body }) {
    const id = ++index;
    py.stdin.write(JSON.stringify({ index: id, auth, body }) + '\n');
    const reply = await lines.next();
    assert.ok(!reply.done);
    const result = JSON.parse(reply.value);
    assert.equal(result.index, id);
    return result;
  }
  try {
    await check(video);
  } finally {
    py.stdin.end();
    if (await status !== 0) {
      console.error('Video verification failed', location);
      throw new Error('Video check failed');
    }
  }
}

async function main() {
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  assert.ok(out && process.env.JM_CLIENT_CLASSES);
  process.env.GCLOUD_PROJECT = project;
  process.env.FIREBASE_CONFIG = JSON.stringify({ projectId: project });
  process.env.JM_IDENTITY_ENVIRONMENT = 'sandbox';
  process.env.LIVEKIT_API_KEY = 'fixture';
  process.env.LIVEKIT_API_SECRET = require('node:crypto').randomUUID();
  process.env.LIVEKIT_WEBSOCKET_URL = 'wss://room.example.invalid';
  delete process.env.USER_PROFILE_UPDATED_PUBSUB_TOPIC;
  const functions = backend('./lib/index');
  const db = backend('firebase-admin/firestore').getFirestore();
  const auth = backend('firebase-admin/auth').getAuth();
  try {
    assert.equal(db.projectId, project);
    const provider = require('./synthetic-identity.cjs').sandbox(db);
    const fixture = { db, auth, functions, provider };
    for (const first of ['Android', 'iOS']) await exercise(fixture, first);
    const { checkIntroductions } = require('./native-introductions.cjs');
    await withVideo(async video => {
      const denyOutsider = await outsider({ ...fixture, video });
      const denyUnverified = (users, revision) => unverifiedContact({ ...fixture, video }, users, revision);
      await checkIntroductions({ ...fixture, video, denyOutsider, denyUnverified }, launch, serve);
    });
  } finally {
    await db.terminate();
  }
}

main().catch(error => {
  console.error('Native contract check failed', error.name, error.stack?.match(/native-clients.cjs:\d+/)?.[0]);
  process.exitCode = 1;
});
