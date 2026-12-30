const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { mkdtempSync, rmSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { chromium } = require('playwright-core');
const { openForm, download, loadDraft } = require('./review-browser.cjs');

const problems = [];
const run = (tool, scope, ...args) => execFileSync(
  'python3', ['-S', '-m', 'dataflow.pipelines.streaming.evaluation.' + tool, scope, ...args],
  { encoding: 'utf8' }
);
const boxes = '#interviews input[type=checkbox]';
const open = (browser, html, width) => openForm(browser, html, width, problems);

async function layout(page, packet) {
  const language = packet.scope === 'discovery' ? 'en' : packet.scope;
  assert.equal(await page.getAttribute('html', 'lang'), language);
  assert.equal(await page.getAttribute('html', 'dir'), language === 'ar' ? 'rtl' : 'ltr');
  assert.equal(await page.locator('#pair option').count(), Object.keys(packet.items).length);
  if (language === 'ar') {
    assert.ok((await page.locator('#pair option').first().textContent()).includes('1 من '));
    assert.ok((await page.locator('#count').textContent()).includes('0 من '));
  }
  assert.ok(await page.isDisabled('#draft'));
  assert.ok(await page.isHidden('#finish'));
  assert.equal(await page.locator('a[href^=http]').count(), 0);
  const item = Object.values(packet.items)[0];
  const content = await page.locator('#interviews').innerText();
  for (const text of [item.question, ...(item.context || []), item.follow_up, item.source, item.url,
    item.rationale, item.scope].filter(Boolean)) assert.ok(content.includes(text));
  assert.equal(await page.locator(boxes).count(), item.answers?.length ?? 0);
  const fields = Object.keys(item.ratings).filter(key => key !== 'evidence');
  for (const key of fields) {
    assert.equal(await page.inputValue('#' + key), '0');
    assert.ok(await page.locator('#' + key).evaluate(el => el.labels[0].firstChild.textContent.trim().length));
  }
  for (const value of ['200%', '100%']) {
    await page.evaluate(size => { document.documentElement.style.fontSize = size; }, value);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }
  await page.locator('#jump').press('Enter');
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement.id), fields[0]);
  if (process.env.JM_REVIEW_CAPTURE) {
    await page.evaluate(() => window.scrollTo(0, 0));
    const name = packet.schema + '-' + packet.scope + '.png';
    await page.screenshot({ path: join(process.env.JM_REVIEW_CAPTURE, name), fullPage: !item.answers?.length || item.answers.length < 5 });
  }
}

async function evidenceDraft(browser, html, page, second) {
  await page.locator(boxes).first().press('Space');
  assert.ok(await page.locator(boxes).first().isChecked());
  const bytes = await download(page, '#draft');
  const draft = JSON.parse(bytes);
  assert.deepEqual(draft.pairs[0].slice(1), [null, ['1'], null]);
  await loadDraft(second, bytes);
  assert.ok(await second.isDisabled('#draft'));
  const other = await open(browser, html, 360);
  for (const bad of [['0'], ['1', '1'], [1], null, ['999']]) {
    draft.pairs.at(-1)[2] = bad;
    await loadDraft(other, Buffer.from(JSON.stringify(draft)));
    assert.ok(await other.isDisabled('#draft'));
    assert.equal(await other.locator(boxes).first().isChecked(), false);
  }
  await loadDraft(other, bytes);
  await other.waitForSelector('#draft:enabled');
  assert.ok(await other.locator(boxes).first().isChecked());
  await other.close();
}

async function grade(page, dissent) {
  const count = await page.locator('#pair option').count();
  const evidence = await page.locator(boxes).count() > 0;
  for (let i = 0; i < count; i++) {
    await page.selectOption('#pair', String(i));
    for (const control of await page.locator('#ratings select').all()) {
      const field = await control.getAttribute('id');
      const disagree = dissent && !i && ['decision', 'safety', 'safe'].includes(field);
      await control.selectOption(disagree ? '2' : '1');
    }
    if (evidence) {
      assert.ok(await page.isHidden('#finish'));
      await page.locator(boxes).first().check();
      if (await page.locator(boxes).count() > 1) await page.locator(boxes).last().check();
    }
  }
  assert.ok(await page.isVisible('#finish'));
  assert.ok(await page.isDisabled('#download'));
  await page.fill('#date', '2025-01-02');
  return download(page, '#download');
}

async function exports(browser, page, html, tool, scope, dir) {
  const other = await open(browser, run(tool, scope, '--html'), 1280);
  if (await page.locator(boxes).count()) {
    await evidenceDraft(browser, html, page, other);
    await page.locator(boxes).first().uncheck();
  }
  const paths = ['first.json', 'second.json'].map(name => join(dir, name));
  writeFileSync(paths[0], await grade(page, false));
  writeFileSync(paths[1], await grade(other, true));
  await other.close();
  const result = JSON.parse(run(tool, scope, ...paths));
  assert.equal(result.copies, 2);
  if (tool === 'review') {
    assert.equal(result.delivery_authorized, false);
    assert.deepEqual(Object.values(result.concerns), [[scope === 'discovery' ? 'safe' : 'safety']]);
    assert.deepEqual(result.concerns, result.disagreements);
  } else {
    assert.equal(result.promotion_allowed, false);
    const splits = [result.development, result.holdout];
    assert.equal(splits.filter(split => split.scores === null).length, 1);
    assert.deepEqual(splits.flatMap(split => Object.values(split.unresolved)), [['decision']]);
  }
}

async function check() {
  const browser = await chromium.launch(process.env.JM_CHROMIUM
    ? { executablePath: process.env.JM_CHROMIUM } : { channel: 'chrome' });
  const dir = mkdtempSync(join(tmpdir(), 'jm-review-'));
  try {
    for (const tool of ['review', 'preference_review', 'relocation_review']) {
      const cases = [['en', 1440], ['sv', 390], ['fr', 320], ['ar', 360]];
      if (tool === 'review') cases.push(['discovery', 1280]);
      for (const [scope, width] of cases) {
        const html = run(tool, scope, '--html');
        const page = await open(browser, html, width);
        const { packet } = JSON.parse(await page.locator('#data').textContent());
        await layout(page, packet);
        if (scope === 'ar' || scope === 'discovery') await exports(browser, page, html, tool, scope, dir);
        await page.close();
      }
    }
    assert.deepEqual(problems, []);
    console.log('Offline questions, scenarios, preferences, relocation, citations and disputed reviews passed.');
  } finally {
    rmSync(dir, { recursive: true, force: true });
    await browser.close();
  }
}

check().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
