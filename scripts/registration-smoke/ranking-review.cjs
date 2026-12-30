const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { mkdtempSync, readFileSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { chromium } = require('playwright-core');

const moduleName = 'dataflow.pipelines.streaming.evaluation.ranking_review';
const run = (...args) => execFileSync('python3', ['-S', '-m', moduleName, ...args], { encoding: 'utf8' });
const fields = ['forward', 'reverse', 'mutual', 'wording_clear'];
const problems = [];

async function open(browser, html, width) {
  const page = await browser.newPage({ offline: true, viewport: { width, height: 840 }, acceptDownloads: true });
  page.setDefaultTimeout(5000);
  page.on('pageerror', error => problems.push(error.name));
  page.on('request', request => problems.push(request.resourceType()));
  page.on('console', message => { if (message.type() === 'error') problems.push('console error'); });
  await page.setContent(html);
  await page.waitForSelector('#forward');
  return page;
}

async function layout(page, scope) {
  const language = scope.split('-')[0];
  assert.equal(await page.getAttribute('html', 'lang'), language);
  assert.equal(await page.getAttribute('html', 'dir'), language === 'ar' ? 'rtl' : 'ltr');
  assert.equal(await page.locator('#pair option').count(), 14);
  assert.equal(await page.locator('article').count(), 72);
  for (const id of fields) {
    assert.equal(await page.inputValue('#' + id), '0');
    assert.ok(await page.locator('#' + id).evaluate(el => el.labels[0].firstChild.textContent.trim().length));
  }
  assert.ok(await page.isDisabled('#draft'));
  assert.ok(await page.isHidden('#finish'));
  for (const size of ['200%', '100%']) {
    await page.evaluate(value => { document.documentElement.style.fontSize = value; }, size);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }
  await page.locator('#jump').press('Enter');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'grade');
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'forward');
  await page.selectOption('#pair', '13');
  await page.click('#next');
  assert.equal(await page.inputValue('#pair'), '0');
  assert.ok(await page.isVisible('#notice'));
}

async function download(page, selector) {
  const [file] = await Promise.all([page.waitForEvent('download'), page.click(selector)]);
  return readFileSync(await file.path());
}

async function loadDraft(page, buffer) {
  await page.locator('#file').setInputFiles({ name: 'draft.json', mimeType: 'application/json', buffer });
  await page.waitForSelector('#notice:visible');
}

async function drafts(browser, html, page, scope) {
  await page.selectOption('#forward', '1');
  await page.click('#next');
  await page.selectOption('#reverse', '4');
  await page.selectOption('#wording_clear', '2');
  const bytes = await download(page, '#draft');
  const saved = JSON.parse(bytes);
  assert.deepEqual(Object.keys(saved).sort(), ['copy', 'index', 'pairs']);
  assert.deepEqual(saved.pairs[1].slice(1), [null, 'unsure', null, false]);
  assert.ok(await page.isDisabled('#load'));
  const other = await open(browser, run(scope, '--html'), 390);
  await loadDraft(other, bytes);
  assert.ok(await other.isDisabled('#draft'));
  await other.close();

  const fresh = await open(browser, html, 360);
  saved.pairs.at(-1)[1] = 'false';
  await loadDraft(fresh, Buffer.from(JSON.stringify(saved)));
  assert.equal(await fresh.inputValue('#forward'), '0');
  assert.ok(await fresh.isDisabled('#draft'));
  await loadDraft(fresh, bytes);
  await fresh.waitForSelector('#draft:enabled');
  assert.equal(await fresh.inputValue('#pair'), '1');
  assert.equal(await fresh.inputValue('#reverse'), '4');
  assert.equal(await fresh.inputValue('#wording_clear'), '2');
  await fresh.click('#previous');
  assert.equal(await fresh.inputValue('#forward'), '1');
  await fresh.close();
}

async function exportReview(page, path) {
  for (let i = 0; i < 14; i++) {
    await page.selectOption('#pair', String(i));
    for (const [j, key] of fields.entries()) await page.selectOption('#' + key, String(j % 3 + 1));
    if (i < 13) assert.ok(await page.isHidden('#finish'));
  }
  assert.ok(await page.isVisible('#finish'));
  assert.ok(await page.isDisabled('#download'));
  await page.fill('#date', '9999-12-31');
  assert.ok(await page.isDisabled('#download'));
  await page.fill('#date', '2025-01-02');
  const [file] = await Promise.all([page.waitForEvent('download'), page.click('#download')]);
  await file.saveAs(path);
  const review = JSON.parse(readFileSync(path));
  assert.equal(review.reviewed_on, '2025-01-02');
  for (const pool of Object.values(review.items)) {
    for (const votes of Object.values(pool.ratings)) {
      assert.deepEqual(votes, { forward: 0, reverse: 1, mutual: 2, wording_clear: true });
    }
  }
}

async function check() {
  const browser = await chromium.launch(process.env.JM_CHROMIUM
    ? { executablePath: process.env.JM_CHROMIUM } : { channel: 'chrome' });
  const dir = mkdtempSync(join(tmpdir(), 'jm-ranking-'));
  try {
    for (const [scope, width] of [['en', 1440], ['sv-mixed', 390], ['fr', 320], ['ar-mixed', 360]]) {
      const html = run(scope, '--html');
      const page = await open(browser, html, width);
      await layout(page, scope);
      if (scope === 'en') await drafts(browser, html, page, scope);
      if (scope === 'ar-mixed') {
        const paths = ['one.json', 'two.json'].map(name => join(dir, name));
        const other = await open(browser, run(scope, '--html'), 1280);
        await exportReview(page, paths[0]);
        await exportReview(other, paths[1]);
        await other.close();
        const comparison = JSON.parse(run(scope, ...paths));
        assert.equal(comparison.holdout.eligible, 7);
        assert.ok(comparison.development.scores.one_way);
        assert.equal(comparison.calibration.holdout.overall.directions, 14);
        assert.equal(comparison.promotion_allowed, false);
      }
      await page.close();
    }
    assert.deepEqual(problems, []);
    console.log('Offline interview review passed in four languages with draft recovery and two complete exports');
  } finally {
    rmSync(dir, { recursive: true, force: true });
    await browser.close();
  }
}

check().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
