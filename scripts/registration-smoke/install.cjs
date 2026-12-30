const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve, join } = require('node:path');

const built = process.argv[2];
const root = built ? resolve(built) : resolve(__dirname, '../..');
const assets = built ? root : join(root, 'public');
const html = readFileSync(join(root, 'index.html'), 'utf8');
const links = html.match(/<link[^>]+rel="manifest"[^>]*>/g);
assert.equal(links?.length, 1);
assert.match(links[0], /href="\/manifest.json"/);
assert.doesNotMatch(html, /maximum-scale|user-scalable/);
assert.equal(html.match(/name="theme-color"/g)?.length, 1);
const manifest = JSON.parse(readFileSync(join(assets, 'manifest.json'), 'utf8'));
assert.equal(manifest.name, 'Just Married');
assert.equal(manifest.short_name, manifest.name);
assert.equal(manifest.start_url, '/');
assert.equal(manifest.scope, '/');
assert.equal(manifest.display, 'standalone');
assert.ok(manifest.icons.some(icon => Number.parseInt(icon.sizes) >= 512));
for (const icon of manifest.icons) {
  assert.match(icon.src, /^\/icons\/jm-[0-9]+\.png$/);
  const file = readFileSync(join(assets, icon.src));
  assert.equal(file.toString('ascii', 1, 4), 'PNG');
  assert.equal(icon.sizes, file.readUInt32BE(16) + 'x' + file.readUInt32BE(20));
  assert.equal(icon.type, 'image/png');
}
if (built) {
  const worker = readFileSync(join(root, 'sw.js'), 'utf8');
  for (const icon of manifest.icons) assert.ok(worker.includes(icon.src.slice(1)));
  assert.ok(worker.includes('manifest.json'));
  assert.ok(!worker.includes('jm-alerts/worker.js'));
  assert.ok(readFileSync(join(root, 'jm-alerts/worker.js'), 'utf8').includes('account_update'));
  const entry = html.match(/<script [^>]*type="module"[^>]*src="(\/assets\/[^"]+\.js)"/);
  assert.ok(entry);
  const script = readFileSync(join(root, entry[1]), 'utf8');
  assert.ok(script.includes('"/sw.js"'));
  assert.ok(worker.includes(entry[1].slice(1)));
}
console.log('Install metadata, icon sizes and page zoom passed.');

async function checkBrowser() {
  const { chromium } = require('playwright-core');
  const { statSync } = require('node:fs');
  const origin = 'http://127.0.0.1:4922';
  // A disposable profile avoids the private-browsing restriction on installability checks.
  const context = await chromium.launchPersistentContext('', {
    ...(process.env.JM_CHROMIUM ? { executablePath: process.env.JM_CHROMIUM } : { channel: 'chrome' }),
    headless: true, serviceWorkers: 'block', viewport: { width: 390, height: 844 },
  });
  try {
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.name));
    await context.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      const file = join(root, route.request().isNavigationRequest() ? 'index.html' : url.pathname);
      if (!file.startsWith(root + '/') || !statSync(file, { throwIfNoEntry: false })?.isFile()) return route.abort();
      return route.fulfill({ path: file });
    });
    await page.goto(origin + '/');
    await page.locator('main.jm-join input[autocomplete="new-password"]').waitFor();
    assert.equal(await page.locator('main input[type="checkbox"]').count(), 0);
    assert.equal(await page.title(), 'Just Married');
    await page.locator('.jm-sign-in a').click();
    await page.locator('input[autocomplete="current-password"]').waitFor();
    await page.locator('.jm-reset').click();
    await page.locator('main.jm-access form input[type=email]').waitFor();
    const client = await context.newCDPSession(page);
    const report = await client.send('Page.getAppManifest');
    assert.equal(JSON.parse(report.data).name, manifest.name);
    assert.deepEqual(report.errors, []);
    const { installabilityErrors } = await client.send('Page.getInstallabilityErrors');
    assert.deepEqual(installabilityErrors.map(item => item.errorId), []);
    assert.deepEqual(errors, []);
    console.log('Chromium manifest and installability checks passed.');
  } finally {
    await context.close();
  }
}

if (built) checkBrowser().catch(error => {
  console.error('Unable to validate the local web bundle.', error.name);
  process.exitCode = 1;
});
