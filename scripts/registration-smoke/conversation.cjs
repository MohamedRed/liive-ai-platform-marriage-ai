const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');

async function checkConversation({ browser, db, auth, url, direct, invited, wa, wali, invalidate }) {
  assert.equal(db.projectId, 'demo-just-married');
  assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9198');
  const pages = [];
  const button = (page, name) => page.getByRole('button', { name, exact: true });
  async function open(uid) {
    const page = await browser.newPage();
    pages.push(page);
    const password = randomUUID();
    const { email } = await auth.updateUser(uid, { email: uid + '@example.invalid', emailVerified: true, password });
    page.setDefaultTimeout(15000);
    await page.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
      ? route.continue() : route.abort());
    await page.goto(new URL('/proposals', url).href);
    await page.evaluate(([address, value]) => window.signInFixture(address, value), [email, password]);
    await button(page, 'Open messages').click();
    await page.getByText('A fictional message', { exact: true }).waitFor();
    return page;
  }
  try {
    const owner = await open(direct);
    const dialog = owner.getByRole('dialog');
    const input = owner.getByLabel('Message', { exact: true });
    await input.fill('   ');
    assert.equal(await button(owner, 'Send message').isDisabled(), true);
    const body = 'Could we discuss family plans?';
    const keys = [];
    await owner.route('**/marriageFunctions-sendSupervisedChatMessage', async route => {
      const data = route.request().postDataJSON().data;
      keys.push(data.idempotencyKey);
      if (keys.length > 1) return route.continue();
      const response = await route.fetch();
      assert.ok(response.ok());
      return route.abort();
    });
    await input.fill(body);
    await button(owner, 'Send message').click();
    await button(owner, 'Retry same message').click();
    await dialog.getByText(body, { exact: true }).waitFor();
    assert.equal(keys.length, 2);
    assert.equal(keys[0], keys[1]);
    assert.equal(await dialog.getByText(body, { exact: true }).count(), 1);
    assert.equal(await owner.evaluate(value =>
      JSON.stringify([localStorage, sessionStorage, location.href, history.state]).includes(value), body), false);
    for (const [width, lang] of [[1440, 'en'], [390, 'sv'], [320, 'fr'], [360, 'ar']]) {
      await owner.setViewportSize({ width, height: 1000 });
      await dialog.locator('header select').selectOption(lang);
      assert.equal(await dialog.getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
      assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
      if (process.env.CAPTURE_DIR) {
        await dialog.screenshot({ path: process.env.CAPTURE_DIR + '/conversation-' + lang + '.png' });
      }
    }
    await dialog.locator('header select').selectOption('en');
    await button(owner, 'Close messages').click();
    assert.equal(await dialog.getByText(body, { exact: true }).count(), 0);
    await button(owner, 'Open messages').click();
    await dialog.getByText(body, { exact: true }).waitFor();
    const other = await open(invited);
    const reply = 'نعم، يمكننا مناقشة ذلك.';
    await other.getByLabel('Message', { exact: true }).fill(reply);
    await button(other, 'Send message').click();
    await other.getByText(reply, { exact: true }).waitFor();
    for (const uid of [wa, wali]) {
      const guardian = await open(uid);
      await guardian.getByText(reply, { exact: true }).waitFor();
      assert.equal(await guardian.getByRole('textbox').count(), 0);
      assert.equal(await button(guardian, 'Send message').count(), 0);
      const text = await guardian.getByRole('dialog').innerText();
      for (const id of [direct, invited, wa, wali]) assert.equal(text.includes(id), false);
    }
    await invalidate();
    for (const page of pages) {
      await button(page, 'Refresh messages').click();
      await page.getByText('Messages are unavailable. Refresh to check access.').waitFor();
      assert.equal(await page.getByRole('listitem').count(), 0);
      assert.equal(await page.getByRole('textbox').count(), 0);
    }
    console.log('Supervised conversation, lost receipt, read-only wali access and four-role revocation passed.');
  } finally {
    await Promise.all(pages.map(page => page.close()));
  }
}

module.exports = { checkConversation };
