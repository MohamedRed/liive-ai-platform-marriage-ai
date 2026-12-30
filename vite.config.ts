import path from 'path';
import checker from 'vite-plugin-checker';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react-swc';
import { VitePWA } from 'vite-plugin-pwa';

// ----------------------------------------------------------------------

const PORT = 8080;

export default defineConfig({
  plugins: [
    react(),
    checker({
      overlay: {
        position: 'tl',
        initialIsOpen: false,
      },
    }),
    VitePWA({
      registerType: 'prompt',
      includeAssets: ['icons/jm-*.png', 'manifest.json'],
      manifest: false,
      workbox: {
        navigateFallbackDenylist: [/^\/__(?:\/|$)/, /^\/jm-alerts(?:\/|$)/, /^\/\.well-known(?:\/|$)/],
        globPatterns: ['**/*.{js,wasm,css,html}', 'icons/jm-*.png', 'manifest.json'],
        globIgnores: ['**/node_modules/**', 'jm-alerts/**'],
      },
    })
  ],
  resolve: {
    alias: [
      {
        find: /^~(.+)/,
        replacement: path.join(process.cwd(), 'node_modules/$1'),
      },
      {
        find: /^src(.+)/,
        replacement: path.join(process.cwd(), 'src/$1'),
      },
      {
        find: /^@liive-marriage-ai\/database-types/,
        replacement: path.join(process.cwd(), 'packages/database-types/src'),
      },
    ],
  },
  server: { port: PORT, host: true },
  preview: { port: PORT, host: true },
});
