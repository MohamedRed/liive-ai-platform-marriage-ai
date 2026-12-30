const assert = require('node:assert/strict');
const { test } = require('node:test');
const { spawnSync } = require('node:child_process');
const { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');

const source = resolve(__dirname, '../..');
const project = 'demo-jm-release';
const publish = ['--project', project, '--publish'];

function rehearse(args, { fail = '', wrapper = 'deploy.sh', env = {} } = {}) {
  const temp = mkdtempSync(join(tmpdir(), 'jm-release-test-'));
  const root = join(temp, 'client');
  const log = join(temp, 'calls');
  const staging = join(temp, 'scratch');
  try {
    for (const dir of ['scripts/deployment', 'scripts/registration-smoke', 'dist']) {
      mkdirSync(join(root, dir), { recursive: true });
    }
    mkdirSync(staging);
    for (const file of ['deploy.sh', 'firebase.json', 'scripts/deployment/deploy.sh', 'scripts/deployment/hosting.cjs',
      'scripts/deployment/hosting-links.cjs']) {
      cpSync(join(source, file), join(root, file));
    }
    writeFileSync(join(root, 'dist/index.html'), 'stale');
    writeFileSync(join(temp, 'yarn'), '#!/bin/bash\n' + [
      'set -eu',
      'echo build >> "$LOG"',
      'test "$1" = build:just-married && test "$2" = --outDir || exit 1',
      'test "$PWD" = "$ROOT"',
      'test "$FAIL" != build',
      'if [[ "$FAIL" != missing ]]; then mkdir "$3"; echo fresh > "$3/index.html"; fi',
      'if [[ "$FAIL" = hidden ]]; then mkdir "$3/assets"; touch "$3/assets/.hidden"; fi',
      'if [[ "$FAIL" = symlink ]]; then ln -s "$ROOT" "$3/other"; fi',
    ].join('\n'), { mode: 0o700 });
    writeFileSync(join(root, 'scripts/registration-smoke/install.cjs'), [
      'const fs = require("node:fs");',
      'fs.appendFileSync(process.env.LOG, "check\\n");',
      'if (process.env.FAIL === "check" || fs.readFileSync(process.argv[2] + "/index.html", "utf8").trim() !== "fresh") process.exit(1);',
    ].join('\n'));
    writeFileSync(join(temp, 'firebase'), '#!/bin/bash\n' + [
      'set -eu',
      'echo firebase >> "$LOG"',
      'test "$*" = "deploy --only hosting --config $PWD/firebase.json --project demo-jm-release --non-interactive"',
      'test "$(cat dist/index.html)" = fresh',
      'node -e \'const c = require("./firebase.json"); if (Object.keys(c).join() !== "hosting" || c.hosting.public !== "dist") process.exit(1)\'',
      'if [[ -n "${JM_REFERRAL_HOST:-}" ]]; then',
      '  test -f dist/.well-known/assetlinks.json && test -f dist/.well-known/apple-app-site-association || exit 1',
      '  node -e \'if (require("./firebase.json").hosting.appAssociation !== "NONE") process.exit(1)\'',
      'else',
      '  test ! -e dist/.well-known',
      'fi',
      'test "$FAIL" != publish',
    ].join('\n'), { mode: 0o700 });

    const result = spawnSync('bash', [join(root, wrapper), ...args], {
      cwd: temp, encoding: 'utf8', timeout: 10000,
      env: {
        PATH: temp + ':' + process.env.PATH, ROOT: root, TMPDIR: staging, LOG: log, FAIL: fail,
        VITE_FIREBASE_PROJECT_ID: project, VITE_FIREBASE_API_KEY: 'demo-key',
        VITE_FIREBASE_AUTH_DOMAIN: 'localhost', VITE_FIREBASE_APPID: 'demo-app', ...env,
      },
    });
    assert.ifError(result.error);
    assert.equal(readFileSync(join(root, 'dist/index.html'), 'utf8'), 'stale');
    assert.deepEqual(require('node:fs').readdirSync(staging), []);
    const calls = existsSync(log) ? readFileSync(log, 'utf8').trim().split('\n') : [];
    return { status: result.status, calls };
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}

test('the project and operation must be explicit and agree with the web client', () => {
  for (const args of [[], publish.slice(0, 2), [...publish, '--force'], ['--project', 'other-project', '--publish']]) {
    assert.deepEqual(rehearse(args), { status: 1, calls: [] });
  }
  assert.deepEqual(rehearse(publish, { env: { VITE_BASE_PATH: '/other' } }), { status: 1, calls: [] });
  assert.deepEqual(rehearse(publish, { env: { VITE_FIREBASE_API_KEY: '' } }), { status: 1, calls: [] });
});

test('failed or missing builds and failed installation checks never deploy stale files', () => {
  for (const fail of ['build', 'missing', 'check']) {
    assert.deepEqual(rehearse(publish, { fail }), { status: 1, calls: fail === 'check' ? ['build', 'check'] : ['build'] });
  }
});

test('both wrappers check the exact new package and propagate a failed upload', () => {
  assert.deepEqual(rehearse(['--project', project, '--check-only']), { status: 0, calls: ['build', 'check'] });
  const calls = ['build', 'check', 'firebase'];
  assert.deepEqual(rehearse(publish, { wrapper: 'scripts/deployment/deploy.sh' }), { status: 0, calls });
  assert.deepEqual(rehearse(publish, { fail: 'publish' }), { status: 1, calls });
});

const { referralFiles, stageLinks } = require('./hosting-links.cjs');
const links = {
  JM_REFERRAL_PROJECT: project,
  JM_REFERRAL_HOST: project + '.web.app',
  JM_ANDROID_SIGNING_SHA256: Array.from({ length: 32 }, (_, i) =>
    i.toString(16).padStart(2, '0')).join(':').toUpperCase(),
  JM_IOS_APP_ID_PREFIX: 'DEMO000001',
};

test('explicit referral settings must describe a complete, matching sandbox site', () => {
  assert.equal(referralFiles(project, {}), null);
  for (const key of Object.keys(links)) {
    assert.throws(() => referralFiles(project, { ...links, [key]: undefined }));
  }
  for (const host of ['https://signup.example', 'first.second.', 'Upper.case', 'a:123', 'example.com/path',
    'different-project.web.app', 'different-project.firebaseapp.com', '.invalid', 'x'.repeat(64) + '.org']) {
    assert.throws(() => referralFiles(project, { ...links, JM_REFERRAL_HOST: host }));
  }
  for (const patch of [
    { JM_REFERRAL_PROJECT: 'demo-other' }, { JM_IOS_APP_ID_PREFIX: 'DEMO000001.com.other' },
    { JM_ANDROID_SIGNING_SHA256: 'bad' }, { JM_ANDROID_SIGNING_SHA256: links.JM_ANDROID_SIGNING_SHA256.slice(3) },
  ]) assert.throws(() => referralFiles(project, { ...links, ...patch }));
  assert.deepEqual(rehearse(publish, { env: { JM_REFERRAL_HOST: 'signup.example' } }), { status: 1, calls: [] });
});

test('the fresh package contains only the two association files for the installed applications', () => {
  const temp = mkdtempSync(join(tmpdir(), 'jm-links-test-'));
  const load = name => readFileSync(join(source, name), 'utf8');
  try {
    const { hosting } = JSON.parse(load('firebase.json'));
    const site = stageLinks(hosting, temp, referralFiles(project, links));
    assert.equal(site.appAssociation, 'NONE');
    assert.ok(!site.ignore.includes('**/.*'));
    assert.ok(site.ignore.includes('**/node_modules/**'));
    const dir = join(temp, '.well-known');
    const names = ['apple-app-site-association', 'assetlinks.json'];
    assert.deepEqual(require('node:fs').readdirSync(dir).sort(), names);
    const [apple, android] = names.map(name => {
      const rule = site.headers.find(header => header.source === '/.well-known/' + name);
      assert.deepEqual(rule.headers, [{ key: 'Content-Type', value: 'application/json' }]);
      return JSON.parse(readFileSync(join(dir, name), 'utf8'));
    });
    const path = '/auth/firebase/sign-up';
    const bundle = 'com.liive.justmarriage';
    const packageName = 'com.justmarriage';
    assert.deepEqual(apple, { applinks: { details: [{
      appIDs: [links.JM_IOS_APP_ID_PREFIX + '.' + bundle], components: [{ '/': path }],
    }] } });
    assert.deepEqual(android, [{
      relation: ['delegate_permission/common.handle_all_urls'],
      target: { namespace: 'android_app', package_name: packageName,
        sha256_cert_fingerprints: [links.JM_ANDROID_SIGNING_SHA256] },
    }]);
    assert.ok(load('native/ios/project.yml').includes('PRODUCT_BUNDLE_IDENTIFIER: ' + bundle + '\n'));
    assert.ok(load('native/ios/Referral.entitlements').includes('applinks:$(JM_REFERRAL_HOST)'));
    assert.ok(load('native/android/app/build.gradle.kts').includes('applicationId = "' + packageName + '"'));
    assert.ok(load('native/android/app/src/ReferralManifest.xml').includes('android:path="' + path + '"'));
    assert.ok(load('native/ios/JustMarriage/SignupReferral.swift').includes(path + '#ref='));
    assert.ok(load('functions-nodejs/scripts/issue-referral.cjs').includes('"' + path + '"'));
    assert.throws(() => stageLinks(hosting, temp, referralFiles(project, links)));
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});

test('enabling associations cannot publish hidden files or follow links outside the bundle', () => {
  for (const fail of ['hidden', 'symlink']) {
    assert.deepEqual(rehearse(publish, { env: links, fail }), { status: 1, calls: ['build'] });
  }
  assert.deepEqual(rehearse(publish, { env: links }), { status: 0, calls: ['build', 'check', 'firebase'] });
});
