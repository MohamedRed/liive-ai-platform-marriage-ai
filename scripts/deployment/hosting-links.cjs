const { mkdirSync, readdirSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

const signupPath = '/auth/firebase/sign-up';
const androidApp = 'com.justmarriage';
const iosApp = 'com.liive.justmarriage';
const dnsName = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
const fingerprint = /^(?:[0-9A-F]{2}:){31}[0-9A-F]{2}$/;

function referralFiles(project, env) {
  const { JM_REFERRAL_HOST: host, JM_REFERRAL_PROJECT: target, JM_IOS_APP_ID_PREFIX: prefix,
    JM_ANDROID_SIGNING_SHA256: certificate } = env;
  if ([host, target, prefix, certificate].every(value => value === undefined)) return null;
  if (!host || host.length > 253 || !dnsName.test(host) || target !== project) {
    throw Error('Provide the reviewed referral host and its matching Hosting project.');
  }
  for (const suffix of ['.web.app', '.firebaseapp.com']) {
    if (host.endsWith(suffix) && host !== project + suffix) {
      throw Error('The referral host must point to the selected default site.');
    }
  }
  if (!prefix || !/^[A-Z0-9]{10}$/.test(prefix) || !certificate || !fingerprint.test(certificate)) {
    throw Error('Check the iOS app ID prefix and the public Android signing certificate fingerprint.');
  }
  return {
    'apple-app-site-association': {
      applinks: { details: [{ appIDs: [prefix + '.' + iosApp], components: [{ '/': signupPath }] }] },
    },
    'assetlinks.json': [{
      relation: ['delegate_permission/common.handle_all_urls'],
      target: { namespace: 'android_app', package_name: androidApp, sha256_cert_fingerprints: [certificate] },
    }],
  };
}

// The Firebase CLI follows symlinks and includes dotfiles. Only relax the hidden
// file exclusion after inspecting the fresh bundle, before creating our own files.
function checkContents(dir) {
  for (const item of readdirSync(dir, { withFileTypes: true })) {
    if (item.name.startsWith('.') || (!item.isFile() && !item.isDirectory())) {
      throw Error('Unexpected hidden file or non-regular entry in the Hosting package.');
    }
    if (item.isDirectory()) checkContents(join(dir, item.name));
  }
}

function stageLinks(hosting, output, files) {
  checkContents(output);
  if (!files) return hosting;
  const dir = join(output, '.well-known');
  mkdirSync(dir);
  const headers = [];
  for (const [file, value] of Object.entries(files)) {
    writeFileSync(join(dir, file), JSON.stringify(value) + '\n', { flag: 'wx' });
    headers.push({
      source: '/.well-known/' + file,
      headers: [{ key: 'Content-Type', value: 'application/json' }],
    });
  }
  return {
    ...hosting,
    appAssociation: 'NONE',
    ignore: hosting.ignore.filter(glob => glob !== '**/.*'),
    headers: [...hosting.headers, ...headers],
  };
}

module.exports = { referralFiles, stageLinks };
