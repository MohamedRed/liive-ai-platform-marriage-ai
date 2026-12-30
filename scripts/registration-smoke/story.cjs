const assert = require('node:assert/strict');
const { resolve } = require('node:path');
const origin = 'http://127.0.0.1:4100/';
const { chromium } = require('playwright-core');

async function keyboard(page) {
  async function key(name, id) {
    await page.keyboard.press(name);
    assert.equal(await page.evaluate(() => document.activeElement.id), id);
    const visible = await page.locator('#' + id).evaluate(el =>
      getComputedStyle(el).outlineStyle !== 'none' && el.getBoundingClientRect().width > 0);
    assert.equal(visible, true);
  }
  await key('Tab', 'language');
  await key('Tab', 'mode');
  await key('Tab', 'next');
  await key('Enter', 'chapter');
  await key('Tab', 'next');
  await key('Tab', 'back');
  await key('Space', 'chapter');
  for (let i = 0; i < 3; i++) {
    await key('Tab', 'next');
    await key('Enter', i === 2 ? 'done' : 'chapter');
  }
  await key('Tab', 'restart');
  await key('Enter', 'chapter');
  await key('Tab', 'next');
  await key('Tab', 'skip');
  await key('Space', 'restart');
  await key('Enter', 'chapter');
}

async function accessibility(page, language) {
  await page.reload();
  await page.selectOption('#language', language);
  assert.equal(await page.getAttribute('html', 'lang'), language);
  assert.equal(await page.locator('option:checked').first().getAttribute('lang'), language);
  await page.emulateMedia({ forcedColors: 'active' });
  await keyboard(page);
  await page.emulateMedia({ forcedColors: 'none', reducedMotion: 'no-preference' });
  await page.selectOption('#mode', 'motion');
  assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
  await page.locator('#play').press('Enter');
  await page.waitForSelector('figure.playing');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.waitForSelector('figure.moving:not(.playing)');
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  assert.equal(await page.evaluate(() => document.getAnimations().every(a => a.playState === 'paused')), true);
  await page.locator('#play').press('Space');
  await page.selectOption('#mode', 'art');
  assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
  await page.setViewportSize({ width: 320, height: 640 });
  await page.evaluate(() => { document.documentElement.style.fontSize = '200%'; });
  for (let i = 0; i < 3; i++) {
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    for (const control of await page.locator('button:visible,select:visible').all()) {
      const box = await control.boundingBox();
      assert.ok(box.width >= 44 && box.height >= 44 && box.x >= 0 && box.x + box.width <= 320);
    }
    await page.locator('#next').press('Enter');
  }
}

async function checkStory() {
  const browser = await chromium.launch(process.env.JM_CHROMIUM
    ? { executablePath: process.env.JM_CHROMIUM } : { channel: 'chrome' });
  try {
    for (const [language, width] of [['en', 1280], ['ar', 360], ['sv', 390], ['fr', 320]]) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, reducedMotion: 'reduce' });
      const problems = [];
      page.setDefaultTimeout(4000);
      page.on('pageerror', e => problems.push(e.message));
      page.on('request', request => {
        if (!request.url().startsWith(origin)) problems.push('External request');
      });
      await page.route('**/*', route => {
        const file = route.request().url().slice(origin.length);
        if (!['index.html', 'story.js', 'copy.js', 'story.css', 'winter.svg', 'train.svg', 'tea.svg'].includes(file)) {
          return route.abort();
        }
        return route.fulfill({ path: resolve(__dirname, '../../dataflow/pipelines/streaming/evaluation/story', file) });
      });
      await page.goto(origin + 'index.html');
      await page.selectOption('#language', language);
      assert.equal(await page.getAttribute('html', 'dir'), language === 'ar' ? 'rtl' : 'ltr');
      assert.equal(await page.isVisible('figure'), false);
      const text = await page.textContent('#scene');
      await page.selectOption('#mode', 'art');
      assert.equal(await page.isVisible('figure'), true);
      assert.equal(await page.isVisible('#play'), false);
      assert.equal(await page.evaluate(() => [...document.images].every(img => img.naturalWidth > 0)), true);
      if (process.env.JM_STORY_CAPTURE) await page.screenshot({ path: '/tmp/story-' + language + '.png' });
      await page.selectOption('#mode', 'motion');
      assert.equal(await page.textContent('#scene'), text);
      assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
      await page.click('#play');
      await page.waitForFunction(() => document.getAnimations().length === 2);
      await page.click('#play');
      await page.waitForFunction(() => document.getAnimations().every(a => a.playState === 'paused'));
      await page.click('#play');
      await page.evaluate(() => document.getAnimations().forEach(a => a.finish()));
      await page.waitForSelector('figure.moving:not(.playing)');
      await page.click('#play');
      await page.waitForSelector('figure.playing');
      await page.click('#next');
      assert.notEqual(await page.textContent('#scene'), text);
      await page.click('#back');
      assert.equal(await page.textContent('#scene'), text);
      for (let i = 0; i < 3; i++) {
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        await page.click('#next');
      }
      assert.equal(await page.isVisible('#done'), true);
      await page.click('#restart');
      await page.click('#skip');
      assert.equal(await page.isVisible('article'), false);
      assert.equal(await page.isVisible('#done'), false);
      assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
      await accessibility(page, language);
      assert.deepEqual(problems, []);
      await page.close();
    }
    console.log('Story reading, illustration, motion preferences, keyboard, text resizing and privacy passed in four languages');
  } finally {
    await browser.close();
  }
}

checkStory().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
