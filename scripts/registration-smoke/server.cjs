const { createServer } = require('node:http');
const { createRequire } = require('node:module');
const { join } = require('node:path');
const { realpathSync } = require('node:fs');
const { build } = require('esbuild');
const backend = createRequire(join(__dirname, '../../functions-nodejs/package.json'));
const { initializeApp } = backend('firebase-admin/app');
const { getAuth } = backend('firebase-admin/auth');
const { getFirestore } = backend('firebase-admin/firestore');
const { issueCampaign } = backend('./lib/domains/users/referrals');
const { sandbox, action } = require('./identity.cjs');
const marriage = backend('./lib/domains/marriage');
const users = backend('./lib/domains/users');
const projectId = 'demo-just-married';

async function start({ applicationHtml } = {}) {
  if (process.env.FIRESTORE_EMULATOR_HOST !== '127.0.0.1:8876' ||
      process.env.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:9198') {
    throw new Error('Both local demo emulators are required.');
  }
  process.env.LIVEKIT_API_KEY = 'synthetic-key';
  process.env.LIVEKIT_API_SECRET = 'only-a-local-test-fixture-secret-for-signing';
  process.env.LIVEKIT_WEBSOCKET_URL = 'wss://room.example.invalid';
  delete process.env.USER_PROFILE_UPDATED_PUBSUB_TOPIC;
  const app = initializeApp({ projectId });
  const db = getFirestore(app);
  const auth = getAuth(app);
  const provider = sandbox(db);
  const link = await issueCampaign(db, 'student-association', new Date(Date.now() + 300000));
  const { outputFiles } = await build({
    entryPoints: [join(__dirname, 'entry.tsx')],
    outdir: 'build', bundle: true, write: false, jsx: 'automatic',
    alias: Object.fromEntries(['react', 'react-dom', 'react-router-dom', 'firebase', 'axios', 'livekit-client'].map((name) =>
      [name, realpathSync(join(__dirname, 'node_modules', name))])),
    tsconfig: join(__dirname, '../../tsconfig.json'),
    define: {
      'import.meta.env': JSON.stringify({
        VITE_JM_DELETION_SANDBOX_PROJECT: projectId, VITE_JM_ALERTS_SANDBOX_PROJECT: projectId,
        VITE_FIREBASE_VAPID_KEY: "offline-fixture",
        VITE_JM_PHONE_AUTH: 'sandbox', VITE_FIREBASE_API_KEY: 'demo-key', VITE_FIREBASE_PROJECT_ID: projectId,
        VITE_FIREBASE_APPID: 'demo-app', VITE_FIREBASE_AUTH_DOMAIN: 'localhost',
      }),
    },
    plugins: [{
      name: 'no-remote-analytics',
      setup(context) {
        context.onResolve({ filter: /^firebase\/analytics$/ }, () => {
          throw Error('No analytics SDK in the participant bundle');
        });
        context.onResolve({ filter: /^firebase\/messaging$/ }, () => ({ path: 'messaging', namespace: 'inbox' }));
        context.onLoad({ filter: /.*/, namespace: 'inbox' }, () => ({
          contents: 'export const isSupported = async () => true; export const getMessaging = () => ({});' +
            'export const getToken = async (_, options) => options.serviceWorkerRegistration.fixture;',
        }));
      },
    }],
  });
  const html = '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<style>body{margin:0}</style><link rel="stylesheet" href="/entry.css"><div id="root"></div>' +
    '<script src="/entry.js"></script>';
  const calls = [];
  const server = createServer(async (request, response) => {
    try {
      if (request.method === 'POST') {
        const name = request.url.split('/').at(-1);
        const handlers = {
          livekitToken: { run: () => ({ room: 'invalid-admission' }) },
          ...Object.fromEntries(['getUserQA', 'getReviewAlerts', 'setReviewAlerts', 'getSupervisedChatMessages', 'sendSupervisedChatMessage', 'manageWali', 'checkInterviewIdentity', 'getReviewableAnswers', 'getMatchOverview', 'getMatchSummary', 'getWaliReviews', 'acceptMatch',
            'declineMatch', 'unmatch', 'reviewIntroduction', 'blockMarriageUser', 'blockAndReportMarriageUser'].map(key => ['marriageFunctions-' + key, marriage[key]])),
          'marriageFunctions-startVoiceInterview': marriage.startVoiceInterview,
          'marriageFunctions-updateUserAnswers': marriage.updateUserAnswers,
          [action]: { run: ({ auth }) => provider.start(auth.uid) },
          'userFunctions-checkAccountRemoval': users.checkAccountRemoval,
          'userFunctions-initializePhoneAccount': users.initializePhoneAccount,
          'userFunctions-updateUserProfile': users.updateUserProfile,
          'userFunctions-recordReferral': users.recordReferral,
          'userFunctions-getNetworkParticipation': users.getNetworkParticipation,
          'userFunctions-setNetworkParticipation': users.setNetworkParticipation,
          'userFunctions-setPartnerPreferences': users.setPartnerPreferences,
        };
        if (!Object.hasOwn(handlers, name)) throw Error('Unknown call');
        const token = await auth.verifyIdToken(request.headers.authorization.slice(7));
        let body = '';
        for await (const chunk of request) body += chunk;
        const { data } = JSON.parse(body);
        calls.push(name);
        const result = await handlers[name].run({ auth: { uid: token.uid, token }, data });
        response.writeHead(200, { 'Content-Type': 'application/json' });
        response.end(JSON.stringify({ result }));
        return;
      }
      const asset = outputFiles.find((file) => file.path.endsWith(request.url));
      response.setHeader('Content-Type', asset ? (request.url.endsWith('.js') ? 'text/javascript' : 'text/css') : 'text/html');
      response.end(asset?.contents ?? applicationHtml ?? html);
    } catch (err) {
      console.error('Call failed', err.code);
      response.writeHead(500);
      response.end();
    }
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  return {
    url: 'http://127.0.0.1:' + server.address().port + '/auth/firebase/sign-up',
    link, calls, db, auth, provider,
    close: async () => { server.close(); await db.terminate(); },
  };
}
module.exports = { start };
