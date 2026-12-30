const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { chromium } = require('playwright-core');
const { start } = require('./server.cjs');
const { checkIdentity } = require('./identity.cjs');
const { checkPreferences } = require('./preferences.cjs');
const { checkWali } = require('./wali.cjs');
const { checkPhone } = require('./phone.cjs');
const { checkWaliScreens } = require('./wali-browser.cjs');
const { checkDeletion } = require('./deletion.cjs');
const { checkNetwork } = require('./network.cjs');

async function main() {
  await require('./video.cjs').checkVideo();
  const browser = await chromium.launch({ headless: true,
    ...(process.env.JM_CHROMIUM ? { executablePath: process.env.JM_CHROMIUM } : { channel: 'chrome' }), });
  let fixture;
  try {
    fixture = await start();
    const { url, link, calls, db, auth } = fixture;
    const errors = [];
    const open = async (fragment, width) => {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      page.setDefaultTimeout(10000);
      page.on('pageerror', (error) => errors.push(error.message));
      await page.route('**/*', (route) => {
        const request = new URL(route.request().url());
        if (request.hostname !== '127.0.0.1') return route.abort();
        return route.continue();
      });
      await page.goto(url + fragment);
      assert.deepEqual(errors, []);
      await page.locator('main').waitFor();
      assert.equal(page.url(), url);
      assert.equal(await page.getByText('Just Married', { exact: true }).count(), 1);
      assert.equal(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage, history.state]))
        .then((state) => state.includes(link.code)), false);
      return page;
    };
    for (const [name, width, language] of [
      ['desktop', 1440, 'en'], ['mobile', 390, 'sv'], ['rtl', 360, 'ar'], ['small', 320, 'fr'],
    ]) {
      const page = await open('#ref=' + link.code, width);
      await page.locator('select').selectOption(language);
      assert.equal(await page.locator('main').getAttribute('dir'), language === 'ar' ? 'rtl' : 'ltr');
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      if (process.env.CAPTURE_DIR) {
        await page.screenshot({ path: process.env.CAPTURE_DIR + '/' + name + '.png', fullPage: true });
      }
      await page.close();
    }
    for (const [fragment, optIn] of [
      ['', false], ['#ref=bad', false], ['#ref=' + link.code, false], ['#ref=' + link.code, true],
    ]) {
      const page = await open(fragment, 390);
      const checkbox = page.getByRole('checkbox');
      assert.equal(await checkbox.count(), Number(fragment.endsWith(link.code)));
      if (await checkbox.count()) assert.equal(await checkbox.isChecked(), false);
      if (optIn) await checkbox.check();
      const email = randomUUID() + '@example.invalid';
      await page.locator('[name=firstName]').fill('Test');
      await page.locator('[name=lastName]').fill('User');
      await page.locator('[name=email]').fill(email);
      const password = randomUUID();
      await page.locator('[name=password]').fill(password);
      await page.locator('[type=submit]').click();
      await page.getByText('Check your inbox').waitFor();
      const { uid } = await auth.getUserByEmail(email);
      const profile = (await db.collection('USER_INFO').doc(uid).get()).data();
      assert.equal(profile.displayName, 'Test User');
      assert.deepEqual(Object.keys(profile).sort(),
        ['createdAt', 'displayName', 'email', 'name', 'updatedAt', 'userId', 'userMetadata']);
      const tokenResponse = await fetch('http://127.0.0.1:9198/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=demo-key', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password, returnSecureToken: true }),
      });
      const { idToken } = await tokenResponse.json();
      assert.ok(idToken);
      const endpoint = 'http://127.0.0.1:8876/v1/projects/demo-just-married/databases/(default)/documents/';
      const headers = { authorization: 'Bearer ' + idToken, 'Content-Type': 'application/json' };
      const own = await fetch(endpoint + 'USER_INFO/' + uid, { headers });
      assert.equal(own.status, 200);
      const { receiptFor } = require('../../functions-nodejs/lib/domains/users/referrals');
      for (const path of ['REGISTRATION_CAMPAIGNS/' + link.campaignId, receiptFor(db, uid).path,
        'USER_SAFETY_BLOCKS/' + uid, 'USER_SAFETY_REPORTS/' + uid, 'USER_SAFETY_ESCALATIONS/' + uid,
        'USER_SAFETY_WARNINGS/' + uid, 'MATCHES/' + uid, 'MATCH_DECISIONS/' + uid, 'MATCH_EXCLUSIONS/' + uid, 'SUPERVISED_CHATS/' + uid]) {
        assert.equal((await fetch(endpoint + path, { headers })).status, 403);
        assert.equal((await fetch(endpoint + path, {
          method: 'PATCH', headers, body: JSON.stringify({ fields: {} }),
        })).status, 403);
      }
      assert.deepEqual(calls.splice(0), ['userFunctions-updateUserProfile',
        ...(optIn ? ['userFunctions-recordReferral'] : [])]);
      assert.equal(profile.matching, undefined);
      if (optIn || !fragment) {
        await auth.updateUser(uid, { emailVerified: true });
        await page.setViewportSize({ width: optIn ? 1440 : 375, height: 900 });
        await page.goto(url.replace('sign-up', 'participation'));
        await page.getByText('You’re not taking part').waitFor();
        if (process.env.CAPTURE_DIR) {
          await page.screenshot({ path: process.env.CAPTURE_DIR + '/choice-' + (optIn ? 'desktop' : 'mobile') + '.png', fullPage: true });
        }
        await checkPreferences(page, db, uid, optIn);
        assert.deepEqual(calls.splice(0), Array(2).fill('userFunctions-setPartnerPreferences'));
        await page.getByRole('button', { name: 'I agree to take part in matching' }).click();
        await page.getByText('You’ve opted in').waitFor();
        const queue = db.collection('MATCHING_REFRESH_QUEUE').doc(uid);
        const before = (await queue.get()).data();
        assert.equal(before.pending, true);
        const enrolled = (await db.collection('USER_INFO').doc(uid).get()).get('matching');
        assert.equal(enrolled.enabled, true);
        assert.equal(enrolled.consentVersion, 'unified-network-v1');
        await page.reload();
        await page.getByRole('button', { name: 'Stop new matching' }).click();
        await page.getByText('You’re not taking part').waitFor();
        assert.equal((await db.collection('USER_INFO').doc(uid).get()).get('matching.enabled'), false);
        assert.notEqual((await queue.get()).get('requestId'), before.requestId);
        assert.deepEqual(calls.splice(0), Array(2).fill('userFunctions-setNetworkParticipation'));
        await checkIdentity(page, fixture, uid, headers, endpoint, optIn);
      }
      await page.close();
    }
    assert.equal((await db.collection('REGISTRATION_CAMPAIGNS').doc(link.campaignId).get()).get('signups'), 1);
    assert.deepEqual(errors, []);
    await require('./alerts.cjs').checkAlerts({ ...fixture, browser });
    await require('./access.cjs').checkAccess(fixture, browser);
    await require('./account.cjs').checkAccount(fixture, browser);
    await checkPhone(fixture, browser);
    await checkWali(fixture);
    await checkWaliScreens(fixture, browser);
    await require('./identity-races.cjs').checkIdentityRaces(fixture);
    await checkNetwork({ ...fixture, browser });
    await checkDeletion(fixture, browser);
    console.log('Four layouts, signup, private attribution, identity, adult access, matching and withdrawal passed.');
  } finally {
    await browser.close();
    await fixture?.close();
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
