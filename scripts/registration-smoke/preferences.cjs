const assert = require('node:assert/strict');

async function checkPreferences(page, db, uid, desktop) {
  const profile = db.doc('USER_INFO/' + uid);
  const minimum = page.locator('[name=minimumAge]');
  await minimum.fill('28');
  await page.locator('[name=maximumAge]').fill('27');
  await page.locator('[name=home]').selectOption('uppsala');
  await page.locator('[name=distance]').fill('63');
  await page.locator('[name=relocate]').check();
  await page.getByRole('button', { name: 'Save preferences' }).click();
  assert.equal(await page.locator('[name=maximumAge]:invalid').count(), 1);
  assert.equal((await profile.get()).get('preferences'), undefined);
  await page.locator('[name=maximumAge]').fill('34');
  await page.locator('[name=home]').selectOption('stockholm');
  assert.equal(await page.locator('[name=relocate]').isChecked(), false);
  const relocate = page.locator('[name=relocate]');
  const incoming = page.locator('[name=incoming]');
  await relocate.check();
  await incoming.check();
  await page.getByRole('button', { name: 'Save preferences' }).click();
  await page.getByText('Preferences saved').waitFor();
  const snapshot = await profile.get();
  assert.deepEqual(snapshot.get('preferences.ageRange'), { min: 28, max: 34 });
  assert.equal(snapshot.get('matching'), undefined);
  assert.deepEqual(snapshot.get('preferences.geography'), {
    home: 'stockholm', maxDistanceKm: 63, relocateTo: ['uppsala'], acceptIncoming: true,
  });
  await page.reload();
  await page.locator('[name=incoming]').waitFor();
  assert.equal(await incoming.isChecked(), true);
  assert.equal(await relocate.isChecked(), true);
  assert.equal(await minimum.inputValue(), '28');
  const languages = desktop ? ['sv', 'en'] : ['fr', 'ar'];
  for (const lang of languages) {
    await page.locator('header select').selectOption(lang);
    assert.equal(await page.locator('main').getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.CAPTURE_DIR) {
      await page.screenshot({ path: process.env.CAPTURE_DIR + '/preferences-' + lang + '.png', fullPage: true });
    }
  }
  await page.locator('header select').selectOption('en');
  for (const city of ['uppsala', 'stockholm']) {
    await page.locator('[name=home]').selectOption(city);
    assert.equal(await relocate.isChecked(), false);
    assert.equal(await incoming.isChecked(), false);
    if (city === 'uppsala') {
      await relocate.check();
      await incoming.check();
    }
  }
  await page.getByRole('button', { name: 'Save preferences' }).click();
  await page.getByText('Preferences saved').waitFor();
  const saved = await profile.get();
  assert.deepEqual(saved.get('preferences.geography'), {
    home: 'stockholm', maxDistanceKm: 63, relocateTo: [], acceptIncoming: false,
  });
  assert.notEqual(saved.get('preferences.revision'), snapshot.get('preferences.revision'));
  assert.equal(saved.get('matching'), undefined);
  await page.reload();
  await incoming.waitFor();
  assert.equal(await relocate.isChecked(), false);
  assert.equal(await incoming.isChecked(), false);
}
module.exports = { checkPreferences };
