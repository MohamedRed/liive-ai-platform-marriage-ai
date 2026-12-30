const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { initializeRegistration } = require('../../functions-nodejs/lib/domains/users/registration');
const { getReviewAlerts, setReviewAlerts } = require('../../functions-nodejs/lib/domains/marriage');

async function checkAlerts({ db, browser, url, auth }) {
  assert.equal(db.projectId, 'demo-just-married');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  const previous = process.env.JM_IDENTITY_ENVIRONMENT;
  process.env.JM_IDENTITY_ENVIRONMENT = 'sandbox';
  const create = async password => {
    const user = await auth.createUser({ email: randomUUID() + '@example.invalid', emailVerified: true, password });
    await initializeRegistration(db, user);
    return user;
  };
  const password = randomUUID();
  const owner = await create(password);
  const second = await create(randomUUID());
  const fake = 'offline-' + randomUUID();
  const session = (user, verified = true) => ({ uid: user.uid, token: { email_verified: verified } });
  const read = user => getReviewAlerts.run({ auth: session(user), data: {} });
  const change = (user, revision, extra = {}, verified = true) => setReviewAlerts.run({
    auth: session(user, verified), data: { enabled: true, revision, hours: [], fcmToken: fake, platform: 'web', ...extra },
  });
  const profile = db.doc('USER_INFO/' + second.uid);
  const registered = (await profile.get()).data();
  await profile.update({ userId: owner.uid });
  await assert.rejects(read(second), { code: 'failed-precondition' });
  await profile.delete();
  await assert.rejects(read(second), { code: 'failed-precondition' });
  await profile.set(registered);
  const initial = await read(owner);
  assert.equal(initial.enabled, false);
  assert.deepEqual(Object.keys(initial).sort(), ['enabled', 'hours', 'revision', 'verified']);
  await assert.rejects(change(owner, initial.revision, {}, false), { code: 'permission-denied' });
  for (const bad of [{ userId: second.uid }, { hours: [{ start: 1, end: 1, days: [5] }] }, { hours: [{}] }]) {
    await assert.rejects(change(owner, initial.revision, bad), { code: 'invalid-argument' });
  }
  const page = await browser.newPage();
  const alerts = [];
  page.on('console', event => { if (event.text().includes(fake)) alerts.push('diagnostic'); });
  page.on('pageerror', () => alerts.push('exception'));
  page.setDefaultTimeout(12000);
  try {
    await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
      ? route.continue() : route.abort());
    await page.addInitScript(token => {
      window.prompts = 0;
      Notification.requestPermission = async () => { window.prompts++; return window.grant ? 'granted' : 'denied'; };
      navigator.serviceWorker.register = async (path, options) => {
        if (path !== '/jm-alerts/worker.js' || options.scope !== '/jm-alerts/') throw Error('Wrong worker');
        return { fixture: token };
      };
    }, fake);
    await page.goto(new URL('/alerts', url).href);
    await page.evaluate(([email, secret]) => window.signInFixture(email, secret), [owner.email, password]);
    const panel = page.getByRole('dialog');
    const button = name => panel.getByRole('button', { name, exact: true });
    await panel.getByText('Alerts are off.').waitFor();
    assert.equal(await page.evaluate(() => window.prompts), 0);
    await button('Enable on this browser').click();
    await panel.getByRole('alert').waitFor();
    assert.equal((await read(owner)).enabled, false);
    await page.evaluate(() => { window.grant = true; });
    await button('Reload settings').click();
    await button('Add hours').click();
    for (const [width, lang] of [[1440, 'en'], [360, 'ar'], [320, 'fr'], [390, 'sv']]) {
      await page.setViewportSize({ width, height: 900 });
      await panel.locator('header select').selectOption(lang);
      assert.equal(await panel.getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
      assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth));
      if (process.env.CAPTURE_DIR) await panel.screenshot({ path: process.env.CAPTURE_DIR + '/alerts-' + lang + '.png' });
    }
    await panel.locator('header select').selectOption('en');
    await button('Enable on this browser').click();
    await panel.getByText('Alerts are on for one device.').waitFor();
    const state = await read(owner);
    assert.equal(state.enabled, true);
    assert.equal(state.hours.length, 1);
    assert.equal(JSON.stringify(state).includes(fake), false);
    await assert.rejects(change(second, (await read(second)).revision), { code: 'failed-precondition' });
    await button('Turn off alerts').click();
    await panel.getByText('Alerts are off.').waitFor();
    await assert.rejects(change(owner, state.revision), { code: 'aborted' });
    const settings = await db.doc('USER_SETTINGS/' + owner.uid).get();
    assert.equal(settings.get('notification.fcmToken'), undefined);
    const audit = await db.collection('AUDIT_LOGS').where('actorUserId', '==', owner.uid).get();
    assert.ok(audit.docs.every(row => !JSON.stringify(row.data()).includes(fake)));
    assert.deepEqual(alerts, []);
    console.log('Explicit alert opt-in, four layouts, device conflict, opt-out and stale update suppression passed.');
  } finally {
    if (previous === undefined) delete process.env.JM_IDENTITY_ENVIRONMENT;
    else process.env.JM_IDENTITY_ENVIRONMENT = previous;
    await page.close();
  }
}

module.exports = { checkAlerts };
