const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { mkdtempSync, readFileSync, rmSync, statSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve, sep } = require('node:path');
const { chromium } = require('playwright-core');
const { start } = require('./server.cjs');
const { account } = require('./wali.cjs');

const project = 'demo-just-married';
const locales = [[1440, 'en'], [320, 'fr'], [360, 'ar'], [390, 'sv']];

function compile(dir) {
  execFileSync(process.execPath, ['--max-old-space-size=6500', '--input-type=module', '-e', `
    import { build } from 'vite';
    const emulator = {
      name: 'loopback-only',
      enforce: 'pre',
      transform(code, id) {
        if (!id.endsWith('/src/lib/firebase.ts')) return;
        return code + \`
          import { connectAuthEmulator } from 'firebase/auth';
          import { connectFirestoreEmulator } from 'firebase/firestore';
          import { connectFunctionsEmulator, getFunctions } from 'firebase/functions';
          if (location.hostname !== '127.0.0.1' || firebaseApp.options.projectId !== 'demo-just-married') {
            throw Error('Local demo only');
          }
          connectAuthEmulator(AUTH, 'http://127.0.0.1:9198', { disableWarnings: true });
          connectFirestoreEmulator(FIRESTORE, '127.0.0.1', 8876);
          connectFunctionsEmulator(getFunctions(firebaseApp), '127.0.0.1', Number(location.port));
        \`;
      },
    };
    await build({ configFile: 'vite.just-married.config.ts', plugins: [emulator], logLevel: 'error',
      build: { outDir: process.env.OUT, emptyOutDir: true } });
  `], {
    cwd: resolve(__dirname, '../..'),
    env: {
      PATH: process.env.PATH, HOME: process.env.HOME, CI: 'true', OUT: dir,
      VITE_FIREBASE_PROJECT_ID: project, VITE_FIREBASE_API_KEY: 'demo-key',
      VITE_FIREBASE_AUTH_DOMAIN: 'localhost', VITE_FIREBASE_APPID: 'demo-app',
    },
  });
}

async function check(page, fixture, root) {
  const origin = new URL(fixture.url).origin;
  const errors = [];
  page.on('pageerror', () => errors.push('Exception'));
  page.setDefaultTimeout(15000);
  await page.route('**/*', route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) {
      if (url.hostname === '127.0.0.1' && ['9198', '8876'].includes(url.port)) return route.continue();
      errors.push('Unexpected external request');
      return route.abort();
    }
    if (request.isNavigationRequest() || request.method() === 'POST') return route.continue();
    const file = join(root, url.pathname);
    if (!file.startsWith(root + sep) || !statSync(file, { throwIfNoEntry: false })?.isFile()) return route.abort();
    return route.fulfill({ path: file });
  });

  for (const [width, lang] of locales) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(origin + '/dashboard/banking?lang=' + lang);
    await page.locator('main.jm-access[lang=' + lang + '] .jm-sign-in a').waitFor();
    assert.equal(new URL(page.url()).pathname, '/404');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.CAPTURE_DIR) {
      await page.screenshot({ path: join(process.env.CAPTURE_DIR, 'missing-' + lang + '.png'), fullPage: true });
    }
  }
  const user = await account(fixture);
  await fixture.provider.start(user.uid);
  await fixture.provider.finish(user.uid, 27);
  await page.goto(origin + '/');
  await page.locator('main select').selectOption('ar');
  await page.locator('.jm-sign-in a').click();
  await page.locator('input[type=email]').fill(user.email);
  await page.locator('input[type=password]').fill(user.password);
  await page.locator('[type=submit]').click();
  await page.locator('main.jm-account[dir=rtl] .jm-summary').waitFor();
  assert.equal(new URL(page.url()).pathname, '/dashboard/assistant');
  assert.equal(await page.locator('.jm-exit').count(), 1);

  for (const [width, lang] of locales) {
    await page.setViewportSize({ width, height: 900 });
    await page.locator('main select').selectOption(lang);
    assert.equal(await page.locator('main').getAttribute('lang'), lang);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.CAPTURE_DIR) {
      await page.screenshot({ path: join(process.env.CAPTURE_DIR, 'compiled-' + lang + '.png'), fullPage: true });
    }
    const buttons = page.locator('main nav button');
    assert.equal(await buttons.count(), 5);
    for (const [index, selector] of ['.jm-profile', 'p:not([role])', 'form', '.jm-summary', '.jm-settings'].entries()) {
      await buttons.nth(index).click();
      const panel = page.getByRole('dialog');
      await panel.locator(selector).first().waitFor();
      assert.equal(await panel.getAttribute('lang'), lang);
      assert.equal(await panel.getByRole('alert').count(), 0);
      await panel.locator('.jm-close button').click();
    }
  }
  await page.locator('main select').selectOption('en');
  await page.getByRole('button', { name: 'Settings', exact: true }).click();
  await page.locator('.jm-settings a').click();
  await page.locator('main [name=home]').selectOption('uppsala');
  await page.locator('[name=incoming]').waitFor();
  await page.locator('.jm-sign-in a').click();
  await page.locator('main nav a').click();
  await page.getByText('Continue to my account').click();
  await page.locator('main.jm-account .jm-exit').click();
  await page.locator('input[autocomplete=current-password]').waitFor();
  assert.equal(new URL(page.url()).pathname, '/auth/firebase/sign-in');
  assert.deepEqual(errors, []);
  console.log('Compiled signup, verified account, five panels, language, preferences, identity and sign-out passed.');
}

async function main() {
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  process.env.JM_IDENTITY_ENVIRONMENT = 'sandbox';
  const dir = mkdtempSync(join(tmpdir(), 'jm-compiled-'));
  let browser;
  let fixture;
  try {
    compile(dir);
    assert.ok(statSync(join(dir, 'jm-alerts/worker.js')).isFile());
    for (const folder of ['assets/images', 'logo', 'fonts']) {
      assert.equal(statSync(join(dir, folder), { throwIfNoEntry: false }), undefined);
    }
    fixture = await start({ applicationHtml: readFileSync(join(dir, 'index.html')) });
    browser = await chromium.launch({ headless: true,
      ...(process.env.JM_CHROMIUM ? { executablePath: process.env.JM_CHROMIUM } : { channel: 'chrome' }) });
    await check(await browser.newPage({ serviceWorkers: 'block' }), fixture, dir);
  } finally {
    await browser?.close();
    await fixture?.close();
    rmSync(dir, { recursive: true, force: true });
  }
}

main().catch(error => {
  const line = error.stack?.split('\n').find(row => row.includes('compiled-account.cjs:'));
  console.error('Compiled account check failed', error.name, line?.match(/compiled-account.cjs:\d+/)?.[0]);
  process.exitCode = 1;
});
