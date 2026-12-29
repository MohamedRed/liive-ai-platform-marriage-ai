const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { invoke, overview } = require('./introductions.cjs');
const { deliverMatchAcceptanceNotification } = require('../../functions-nodejs/lib/domains/marriage/match-notifications');

async function checkProposals({ db, auth, browser, url, direct, other }) {
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  const page = await browser.newPage();
  const password = randomUUID();
  const { email } = await auth.updateUser(direct, { password });
  page.setDefaultTimeout(12000);
  await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
    ? route.continue() : route.abort());
  try {
    await page.goto(new URL('/proposals', url).href);
    await page.evaluate(([address, value]) => window.signInFixture(address, value), [email, password]);
    const dialog = page.getByRole('dialog');
    await dialog.getByText(/Estimated compatibility 80%/).waitFor();
    assert.equal((await dialog.innerText()).includes(other), false);
    assert.equal((await dialog.innerText()).includes('private'), false);
    const button = name => dialog.getByRole('button', { name, exact: true });
    for (const [width, lang] of [[1440, 'en'], [360, 'ar'], [320, 'fr'], [390, 'sv']]) {
      await page.setViewportSize({ width, height: 800 });
      await dialog.locator('select').selectOption(lang);
      assert.equal(await dialog.getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
      assert.equal(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth), true);
      if (process.env.CAPTURE_DIR) {
        await dialog.screenshot({ path: process.env.CAPTURE_DIR + '/proposals-' + lang + '.png' });
      }
    }
    await dialog.locator('select').selectOption('en');
    await button('Decline').click();
    await button('Cancel').click();
    await button('Accept').click();
    await button('Withdraw').waitFor();
    const [accepted] = await overview(direct);
    assert.equal(accepted.accepted, true);
    await page.goto(new URL('/progress', url).href);
    await dialog.getByText('80%', { exact: true }).waitFor();
    assert.deepEqual(await dialog.locator('dd').allTextContents(), ['0', '1', '80%']);
    await invoke('acceptMatch', other, { matchedUserId: direct, revision: accepted.revision });
    const events = await db.collection('MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX')
      .where('revision', '==', accepted.revision).get();
    assert.equal(events.size, 2);
    await invoke('blockMarriageUser', other, { targetUserId: direct });
    for (const doc of events.docs) {
      await db.doc('USER_SETTINGS/' + doc.get('waliId')).set({ notification: { fcmToken: 'fixture' } });
      let sent = false;
      const result = await deliverMatchAcceptanceNotification(db, { send: async () => { sent = true; } }, doc);
      assert.equal(sent, false);
      assert.equal(result, 'skipped');
      assert.deepEqual(await invoke('getWaliReviews', doc.get('waliId')), []);
    }
    await page.goto(new URL('/proposals', url).href);
    await dialog.getByText('You have no current proposals.').waitFor();
    assert.deepEqual(await overview(other), []);
    let admissions = 0;
    page.on('request', request => { if (request.url().endsWith('/livekitToken')) admissions++; });
    for (const [width, lang] of [[1440, 'en'], [360, 'ar']]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto(new URL('/video?' + lang, url).href);
      await dialog.getByRole('status').waitFor();
      assert.equal(await dialog.getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
      assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
      if (process.env.CAPTURE_DIR) {
        await dialog.screenshot({ path: process.env.CAPTURE_DIR + '/video-' + lang + '.png' });
      }
      assert.equal(admissions, lang === 'en' ? 0 : 1);
      await dialog.getByRole('button').first().click();
      await dialog.getByRole('alert').waitFor();
      assert.equal(await dialog.locator('video,audio').count(), 0);
      assert.equal(admissions, lang === 'en' ? 1 : 2);
    }
    console.log('Explicit video admission and invalid grant rejection passed.');
    console.log('Proposal screens, explicit acceptance, block and pending delivery suppression passed.');
  } finally {
    await page.close();
  }
}

module.exports = { checkProposals };
