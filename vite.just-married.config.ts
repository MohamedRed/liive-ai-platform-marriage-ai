import { readFileSync } from 'node:fs';
import { defineConfig, mergeConfig } from 'vite';
import base from './vite.config';

export default mergeConfig(base, defineConfig({
  envDir: 'scripts/deployment',
  publicDir: false,
  build: { outDir: 'dist-just-married' },
  plugins: [{
    name: 'just-married-entry',
    generateBundle() {
      const assets = ['manifest.json', 'icons/jm-180.png', 'icons/jm-1024.png', 'jm-alerts/worker.js'];
      for (const fileName of assets) {
        this.emitFile({ type: 'asset', fileName, source: readFileSync('public/' + fileName) });
      }
    },
    transformIndexHtml: {
      order: 'pre',
      handler(html) {
        const entry = 'src="/src/main.tsx"';
        if (html.split(entry).length !== 2) throw Error('Expected exactly one web entry.');
        return html.replace(entry, 'src="/src/participant.tsx"');
      },
    },
  }],
}));
