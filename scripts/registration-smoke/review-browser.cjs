const { readFileSync } = require('node:fs');

async function openForm(browser, html, width, problems) {
  const page = await browser.newPage({ offline: true, viewport: { width, height: 840 }, acceptDownloads: true });
  page.setDefaultTimeout(5000);
  page.on('pageerror', error => problems.push(error.name));
  page.on('request', request => problems.push(request.resourceType()));
  page.on('console', message => { if (message.type() === 'error') problems.push('console error'); });
  await page.setContent(html);
  await page.locator('#ratings select').first().waitFor();
  return page;
}

async function download(page, selector) {
  const [file] = await Promise.all([page.waitForEvent('download'), page.click(selector)]);
  return readFileSync(await file.path());
}

async function loadDraft(page, buffer) {
  await page.locator('#file').setInputFiles({ name: 'draft.json', mimeType: 'application/json', buffer });
  await page.waitForSelector('#notice:visible');
}

module.exports = { openForm, download, loadDraft };
