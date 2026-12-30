const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');

const { initializeRegistration } = require('../../functions-nodejs/lib/domains/users/registration');

async function checkAccess({ url, auth, db }, browser) {
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  assert.equal(db.projectId, 'demo-just-married');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  const page = await browser.newPage();
  const signIn = url.replace('/sign-up', '/sign-in');
  const reset = url.replace('/sign-up', '/reset-password');
  const email = randomUUID() + '@example.invalid';
  const password = randomUUID();
  const errors = [];
  page.on('pageerror', () => errors.push('Browser error'));
  page.on('request', request => {
    const target = decodeURIComponent(request.url());
    if (target.includes('@example.invalid') || target.includes(password)) errors.push('Private URL');
  });
  await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
    ? route.continue() : route.abort());
  page.setDefaultTimeout(10000);
  const submit = page.locator('button[type=submit]');
  const fill = async address => {
    await page.locator('input[type=email]').fill(address);
    await page.locator('input[type=password]').fill(password);
    await submit.click();
  };
  const checkLayout = async (lang, screen) => {
    await page.locator('main[lang=' + lang + ']').waitFor();
    assert.equal(await page.locator('main').getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.CAPTURE_DIR) {
      await page.screenshot({ path: process.env.CAPTURE_DIR + '/' + screen + '-' + lang + '.png', fullPage: true });
    }
  };
  try {
    for (const [width, lang] of [[1440, 'en'], [320, 'fr'], [390, 'sv'], [360, 'ar']]) {
      await page.setViewportSize({ width, height: 850 });
      await page.goto(url);
      await page.locator('select').selectOption(lang);
      await page.locator('.jm-sign-in a').click();
      await checkLayout(lang, 'sign-in');
      assert.equal(new URL(page.url()).searchParams.get('lang'), lang === 'en' ? null : lang);
      await page.locator('.jm-reset').click();
      await checkLayout(lang, 'reset');
      await page.locator('.jm-sign-in a').click();
      await page.locator('main[lang=' + lang + '] input[type=password]').waitFor();
    }
    const user = await auth.createUser({ email, password });
    const { uid } = user;
    // The local Auth emulator has no Functions trigger for account creation.
    await initializeRegistration(db, user);
    await page.goto(signIn);
    await fill(email);
    await page.getByRole('alert').waitFor();
    assert.equal(await page.evaluate(() => window.hasSignedInAccount()), false);
    const error = await page.getByRole('alert').textContent();
    await page.reload();
    await fill(randomUUID() + '@example.invalid');
    await page.getByRole('alert').waitFor();
    assert.equal(await page.getByRole('alert').textContent(), error);

    let confirmation;
    for (const address of [email, randomUUID() + '@example.invalid']) {
      await page.goto(reset);
      await page.locator('input[type=email]').fill(address);
      await submit.click();
      const message = page.getByRole('status');
      await message.waitFor();
      assert.equal(page.url(), reset);
      assert.ok(await page.evaluate(value =>
        !JSON.stringify([sessionStorage, localStorage, history.state, document.body.textContent]).includes(value), address));
      assert.equal(await page.locator('input').count(), 0);
      const response = await message.textContent();
      if (confirmation) assert.equal(response, confirmation);
      else confirmation = response;
      assert.ok(response.includes('If this address has an account'));
    }
    const outbox = await fetch('http://127.0.0.1:9198/emulator/v1/projects/demo-just-married/oobCodes');
    const { oobCodes } = await outbox.json();
    assert.equal(oobCodes.filter(record => record.email === email && record.requestType === 'PASSWORD_RESET').length, 1);
    await auth.updateUser(uid, { emailVerified: true });
    await page.goto(signIn);
    await fill(email);
    await page.getByText('Continue to Stripe').waitFor();
    assert.equal(await page.evaluate(() => window.hasSignedInAccount()), true);
    assert.deepEqual(errors, []);
    console.log('Multilingual sign-in, private reset requests and verified access passed.');
  } finally {
    await page.close();
  }
}
module.exports = { checkAccess };
