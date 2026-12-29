const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { account } = require('./wali.cjs');
const { updateUserAnswers } = require('../../functions-nodejs/lib/domains/marriage');

async function checkAccount(fixture, browser) {
  const { db, provider, url } = fixture;
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  const user = await account(fixture);
  await provider.start(user.uid);
  await provider.finish(user.uid, 29);
  const profile = db.doc('QAS/' + user.uid);
  const question = { section: 'Family', question: 'How would you spend a weekend?',
    answer: 'At the library.', layer: 3, createdAt: new Date() };
  await profile.update({ questions: { weekend: question } });
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on('pageerror', () => errors.push('Account error'));
  await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
    ? route.continue() : route.abort());
  const button = name => page.getByRole('button', { name, exact: true });
  const edit = () => button('Edit answer').click();
  const stored = async () => (await profile.get()).get('questions.weekend');
  try {
    await page.goto(new URL('/dashboard/home', url).href);
    await page.evaluate(([email, password]) => window.signInFixture(email, password), [user.email, user.password]);
    await page.locator('main .jm-summary').waitFor();
    for (const [width, lang] of [[1440, 'en'], [320, 'fr'], [390, 'sv'], [360, 'ar']]) {
      await page.setViewportSize({ width, height: 850 });
      await page.locator('main select').selectOption(lang);
      assert.equal(await page.locator('main').getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
      assert.equal(new URL(page.url()).searchParams.get('lang'), lang === 'en' ? null : lang);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.locator('main nav button').first().click();
      const dialog = page.locator('dialog[open]');
      await dialog.locator('summary').click();
      await dialog.getByText(question.answer).waitFor();
      assert.equal(await dialog.getAttribute('lang'), lang);
      assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
      if (process.env.CAPTURE_DIR) {
        await page.screenshot({ path: process.env.CAPTURE_DIR + '/answers-' + lang + '.png' });
      }
      await dialog.locator('.jm-close button').click();
      if (process.env.CAPTURE_DIR) {
        await page.screenshot({ path: process.env.CAPTURE_DIR + '/account-' + lang + '.png', fullPage: true });
      }
    }
    await page.locator('main select').selectOption('en');
    await button('My profile').click();
    await page.locator('summary').click();
    await edit();
    await page.getByRole('textbox').fill('Not saved');
    await button('Discard').click();
    assert.equal((await stored()).answer, question.answer);
    await edit();
    const change = { source: 'profile', questionId: 'weekend', requestId: randomUUID(), confirmed: true,
      expectedRevision: 'legacy', answer: 'A family visit.' };
    await updateUserAnswers.run({ auth: { uid: user.uid, token: { email_verified: true } }, data: change });
    await page.getByRole('textbox').fill('A stale edit');
    await button('Confirm and save').click();
    await page.getByRole('alert').waitFor();
    assert.equal((await stored()).revision, change.requestId);
    await button('Discard').click();
    await page.getByText(change.answer).waitFor();
    await edit();
    const answer = 'Walking together.';
    await page.getByRole('textbox').fill(answer);
    await button('Confirm and save').click();
    await page.getByRole('textbox').waitFor({ state: 'detached' });
    await page.getByText(answer).waitFor();
    assert.equal((await stored()).answer, answer);
    assert.notEqual((await stored()).revision, change.requestId);
    await button('Close').click();
    await page.locator('main .jm-summary dd').filter({ hasText: /^1$/ }).waitFor();
    await button('Sign out').click();
    await page.locator('main').waitFor({ state: 'detached' });
    assert.equal(await page.evaluate(() => window.hasSignedInAccount()), false);
    assert.deepEqual(errors, []);
    console.log('Account, language, discarded and stale profile edits, confirmed save and sign-out passed.');
  } finally {
    await page.close();
  }
}

module.exports = { checkAccount };
