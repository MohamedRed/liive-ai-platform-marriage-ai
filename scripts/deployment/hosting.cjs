const { execFileSync } = require('node:child_process');
const { lstatSync, mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');

const { referralFiles, stageLinks } = require('./hosting-links.cjs');

const root = resolve(__dirname, '../..');

function release(args) {
  const [flag, project, mode] = args;
  if (flag !== '--project' || !project || !/^[a-z][a-z0-9-]{4,28}[a-z0-9]$/.test(project) ||
      args.length !== 3 || !['--check-only', '--publish'].includes(mode)) {
    throw Error('Use --project PROJECT_ID followed by --check-only or --publish.');
  }
  if (project !== process.env.VITE_FIREBASE_PROJECT_ID) {
    throw Error('Export the same VITE_FIREBASE_PROJECT_ID as the selected Hosting project.');
  }
  for (const name of ['VITE_FIREBASE_APPID', 'VITE_FIREBASE_AUTH_DOMAIN', 'VITE_FIREBASE_API_KEY']) {
    if (!process.env[name]?.trim()) throw Error('Missing ' + name);
  }
  if (process.env.VITE_BASE_PATH) throw Error('Hosting requires the site root.');
  const { hosting } = JSON.parse(readFileSync(join(root, 'firebase.json'), 'utf8'));
  if (!hosting || hosting.public !== 'dist' ||
      Object.keys(hosting).some(k => !['public', 'ignore', 'rewrites', 'headers'].includes(k))) {
    throw Error('Review the Hosting target before publishing.');
  }

  const links = referralFiles(project, process.env);
  const staging = mkdtempSync(join(tmpdir(), 'jm-hosting-'));
  const output = join(staging, 'dist');
  const config = join(staging, 'firebase.json');
  try {
    execFileSync('yarn', ['build:just-married', '--outDir', output], { cwd: root, stdio: 'inherit' });
    if (!lstatSync(output).isDirectory() || !lstatSync(join(output, 'index.html')).isFile()) {
      throw Error('The build did not produce a new Hosting package.');
    }
    const site = stageLinks(hosting, output, links);
    execFileSync(process.execPath, ['scripts/registration-smoke/install.cjs', output],
      { cwd: root, stdio: 'inherit' });
    if (mode === '--check-only') {
      console.log('Hosting package checked. No files uploaded.');
      return;
    }
    writeFileSync(config, JSON.stringify({ hosting: site }), { flag: 'wx' });
    execFileSync('firebase', ['deploy', '--only', 'hosting', '--config', config,
      '--project', project, '--non-interactive'], { cwd: staging, stdio: 'inherit' });
  } finally {
    rmSync(staging, { recursive: true, force: true });
  }
}

try {
  release(process.argv.slice(2));
} catch (error) {
  console.error(error.status !== undefined ? 'Hosting command failed.' : error.message);
  process.exitCode = 1;
}
