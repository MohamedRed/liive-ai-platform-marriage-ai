const assert = require('node:assert/strict');
const { account } = require('./wali.cjs');

async function checkWaliScreens(fixture, browser) {
  const { db, provider, url } = fixture;
  assert.equal(db.projectId, 'demo-just-married');
  const onboarding = new URL('/dashboard/onboarding', url).href;
  const participant = await account(fixture);
  const wali = await account(fixture);
  await provider.start(participant.uid);
  await provider.finish(participant.uid, 27);
  const errors = [];
  const open = async user => {
    const page = await browser.newPage();
    page.setDefaultTimeout(12000);
    page.on('pageerror', () => errors.push('Page error'));
    await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
      ? route.continue() : route.abort());
    await page.goto(onboarding);
    await page.evaluate(([email, password]) => window.signInFixture(email, password), [user.email, user.password]);
    return page;
  };
  const person = await open(participant);
  const guardian = await open(wali);
  const button = (scope, name) => scope.getByRole('button', { name, exact: true });
  const pane = person.getByRole('dialog');
  const other = guardian.getByRole('dialog');
  async function inspect(page, dialog, layouts) {
    for (const [width, language] of layouts) {
      await page.setViewportSize({ width, height: 850 });
      await dialog.locator('header select').selectOption(language);
      assert.equal(await dialog.getAttribute('dir'), language === 'ar' ? 'rtl' : 'ltr');
      assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
      if (process.env.CAPTURE_DIR) {
        await dialog.screenshot({ path: process.env.CAPTURE_DIR + '/wali-' + language + '.png' });
      }
    }
    await dialog.locator('header select').selectOption('en');
  }
  async function secret(page, dialog) {
    const code = await dialog.locator('code').innerText();
    assert.ok(code.length === 24);
    assert.equal(await page.evaluate(value =>
      JSON.stringify([localStorage, sessionStorage, location.href, history.state]).includes(value), code), false);
    return code;
  }
  try {
    await button(person, 'Wali relationship').click();
    await button(pane, 'Create invitation').waitFor();
    await inspect(person, pane, [[1440, 'en'], [390, 'sv']]);
    await pane.locator('form select').selectOption('uncle');
    await button(pane, 'Create invitation').click();
    const invite = await secret(person, pane);
    await button(guardian, 'I have a wali invitation').click();
    await button(other, 'Use this account as a wali').waitFor();
    await inspect(guardian, other, [[320, 'fr'], [360, 'ar']]);
    await other.locator('form select').selectOption('uncle');
    await other.getByLabel('Invitation code').fill(invite);
    await button(other, 'Use this account as a wali').click();
    await other.getByText('Close this window to verify your identity before confirming.').waitFor();
    await button(other, 'Close').click();
    await provider.start(wali.uid);
    await provider.finish(wali.uid, 51);
    await button(guardian, 'Wali review alerts').click();
    await other.getByText('Alerts are off.').waitFor();
    assert.equal(await other.getByRole('link').count(), 0);
    await button(other, 'Close').click();
    await button(guardian, 'Introductions').click();
    await other.getByText('You have no current proposals.').waitFor();
    await button(other, 'Close').click();
    await button(guardian, 'Wali relationship').click();
    await button(other, 'Confirm and get return code').click();
    const reply = await secret(guardian, other);
    await button(pane, 'Refresh').click();
    await pane.getByLabel('Return code').fill(reply);
    await button(pane, 'Confirm relationship').click();
    await pane.getByText('You both confirmed this relationship.').waitFor();
    assert.equal(await pane.locator('code').count(), 0);
    await button(pane, 'End relationship').click();
    await pane.getByText('This will end access to introductions through this relationship.').waitFor();
    await button(pane, 'End relationship').click();
    await button(pane, 'Create invitation').waitFor();
    assert.equal((await db.doc('USER_WALI_RELATION_VERIFICATIONS/' + participant.uid + '_' + wali.uid)
      .get()).get('status'), 'revoked');
    assert.deepEqual(errors, []);
    console.log('Independent wali and participant browsers, private codes, role routing and removal passed.');
  } finally {
    await person.close();
    await guardian.close();
  }
}
module.exports = { checkWaliScreens };
