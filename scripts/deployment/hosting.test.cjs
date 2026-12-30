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
    for (const file of ['deploy.sh', 'firebase.json', 'scripts/deployment/deploy.sh', 'scripts/deployment/hosting.cjs']) {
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
