const assert = require('node:assert/strict');

async function checkPhone({ auth, db, url, link, provider }, browser) {
  assert.equal(db.projectId, 'demo-just-married');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8876');
  const endpoint = 'http://127.0.0.1:9198/emulator/v1/projects/demo-just-married/verificationCodes';
  const campaign = db.doc('REGISTRATION_CAMPAIGNS/' + link.campaignId);
  const original = (await campaign.get()).get('signups');
  const errors = [];
  for (const [index, number, count] of [[0, '+12025550145', false], [1, '+12025550145', true],
    [2, '+12025550146', true]]) {
    const page = await browser.newPage();
    page.setDefaultTimeout(12000);
    page.on('pageerror', () => errors.push('Browser exception'));
    await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
      ? route.continue() : route.abort());
    try {
      await page.goto(url + '?method=phone#ref=' + link.code);
      const phone = page.locator('input[name=number]');
      await phone.waitFor();
      if (index === 0) {
        for (const [width, lang] of [[1440, 'en'], [390, 'sv'], [320, 'fr'], [360, 'ar']]) {
          await page.setViewportSize({ width, height: 850 });
          await page.locator('select').selectOption(lang);
          assert.equal(await page.locator('main').getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
          if (process.env.CAPTURE_DIR) {
            await page.screenshot({ path: process.env.CAPTURE_DIR + '/phone-' + lang + '.png', fullPage: true });
          }
        }
        await page.locator('select').selectOption('en');
        await page.getByText('Use email instead').click();
        await page.getByRole('button', { name: 'Continue by phone' }).click();
        await phone.fill('123');
        await page.getByText('Send code').click();
        await page.getByRole('alert').waitFor();
        assert.equal((await (await fetch(endpoint)).json()).verificationCodes.length, 0);
      }
      const consent = page.getByRole('checkbox');
      assert.equal(await consent.isChecked(), false);
      if (count) await consent.check();
      await phone.fill(number);
      await page.getByText('Send code').click();
      const input = page.locator('[name=verification]');
      await input.waitFor();
      const response = await (await fetch(endpoint)).json();
      const fixture = response.verificationCodes.find(item => item.phoneNumber === number);
      assert.ok(fixture && /^\d{6}$/.test(fixture.code));
      if (index === 0) {
        await input.fill(fixture.code === '111111' ? '222222' : '111111');
        await page.getByText('Verify and continue').click();
        await page.getByRole('alert').waitFor();
        await assert.rejects(auth.getUserByPhoneNumber(number), { code: 'auth/user-not-found' });
      }
      await input.fill(fixture.code);
      await page.getByText('Verify and continue').click();
      await page.getByText('Continue to Stripe').waitFor();
      const { uid } = await auth.getUserByPhoneNumber(number);
      const profile = (await db.doc('USER_INFO/' + uid).get()).data();
      assert.equal(profile.userId, uid);
      assert.equal(JSON.stringify(profile).includes(number), false);
      assert.equal(profile.matching, undefined);
      assert.equal((await db.doc('ID_VERIFICATIONS/' + uid).get()).exists, false);
      assert.equal(await page.getByText('Continue to my account').count(), 0);
      assert.equal((await campaign.get()).get('signups'), original + Number(index === 2));
      if (index === 2) {
        assert.equal(await page.evaluate(() => window.readReviewFixture()), 'denied');
        await provider.start(uid);
        await provider.finish(uid, 26);
        await page.getByText('Continue to my account').waitFor();
        await page.goto(new URL('/dashboard/assistant', url).href);
        await page.getByText('Protected account').waitFor();
        assert.deepEqual(await page.evaluate(() => window.readReviewFixture()), { answers: [] });
      }
    } finally {
      await page.close();
    }
  }
  assert.deepEqual(errors, []);
  console.log('Emulated phone registration, wrong code, independent identity and optional attribution passed.');
}
module.exports = { checkPhone };
