import { createHash } from 'node:crypto'
import { createReadStream, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Plugin } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

const require = createRequire(import.meta.url)

/**
 * Serves the files receipt OCR (tesseract.js) downloads, from our own site instead of a CDN,
 * at /ocr/<hash>/<file>. They are fetched only when someone opens the receipt scanner.
 * The hash changes whenever a file does, so the browser never mixes old and new files.
 */
function ocrFiles() {
  const tesseractDir = dirname(require.resolve('tesseract.js/package.json'))
  const coreDir = dirname(require.resolve('tesseract.js-core/package.json', { paths: [tesseractDir] }))
  const files: Record<string, string> = {
    'worker.min.js': join(tesseractDir, 'dist/worker.min.js'),
    // Text-recognition engine builds without the old (pre-LSTM) engine. Tesseract picks the
    // fastest one the device supports; each device downloads only one.
    ...Object.fromEntries(
      ['', '-simd', '-relaxedsimd'].map((build) => {
        const name = `tesseract-core${build}-lstm.wasm.js`
        return [name, join(coreDir, name)]
      }),
    ),
    // Language models: "best_int" is the accurate model, stored compactly.
    'heb.traineddata.gz': require.resolve('@tesseract.js-data/heb/4.0.0_best_int/heb.traineddata.gz'),
    'eng.traineddata.gz': require.resolve('@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz'),
  }

  const hash = createHash('sha256')
  for (const file of Object.values(files)) hash.update(readFileSync(file))
  const dir = `ocr/${hash.digest('hex').slice(0, 10)}/`

  const plugin: Plugin = {
    name: 'pantrypal-ocr-files',
    // npm run dev: serve the files straight from node_modules.
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const path = req.url?.split('?')[0] ?? ''
        const name = path.startsWith(`/${dir}`) ? path.slice(dir.length + 1) : ''
        const file = Object.hasOwn(files, name) ? files[name] : undefined
        if (!file) return next()
        res.setHeader('Content-Type', name.endsWith('.js') ? 'text/javascript' : 'application/octet-stream')
        createReadStream(file).pipe(res)
      })
    },
    // npm run build: copy them into dist/.
    generateBundle() {
      for (const [name, file] of Object.entries(files)) {
        this.emitFile({ type: 'asset', fileName: dir + name, source: readFileSync(file) })
      }
    },
  }
  return { plugin, dir }
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // '' loads every variable from .env, not only VITE_* ones (those are the only ones sent to the browser).
  const env = loadEnv(mode, process.cwd(), '')

  for (const name of ['VITE_API_URL', 'API_PROXY_TARGET']) {
    if (!env[name]) {
      throw new Error(`Missing ${name}. Copy client/.env.example to client/.env.`)
    }
  }

  // Forward /api/* to the backend so the client can call relative URLs.
  const proxy = {
    '/api': {
      target: env.API_PROXY_TARGET,
      changeOrigin: true,
    },
  }

  const ocr = ocrFiles()

  return {
    // Where the client finds the OCR files (see ocrFiles above).
    define: { __OCR_DIR__: JSON.stringify(ocr.dir) },
    plugins: [
      react(),
      ocr.plugin,
      // Makes the app installable and lets it open offline. Only active in the
      // production build (npm run build + npm run preview), not in npm run dev.
      VitePWA({
        // A new version installs in the background and is used on the next visit,
        // so nobody gets reloaded in the middle of a form.
        registerType: 'autoUpdate',
        manifest: {
          name: 'PantryPal',
          short_name: 'PantryPal',
          description: 'Track your pantry, waste less food, and shop smarter.',
          theme_color: '#2F6B3F',
          background_color: '#ffffff',
          display: 'standalone',
          start_url: '/',
          scope: '/',
          // Generated from public/favicon.svg with:
          //   npx pwa-assets-generator --preset minimal-2023 public/favicon.svg
          icons: [
            { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
            { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
            { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
            { src: 'maskable-icon-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          ],
        },
        workbox: {
          // Save every file of the built app on install, so it opens with no connection.
          globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}'],
          // ...except the OCR files (about 8 MB per device): they're saved on first use instead (below).
          globIgnores: ['ocr/**'],
          // Any page URL (e.g. /signup) opens the cached app, which then shows the right page.
          navigateFallback: 'index.html',
          // ...except API URLs, which must always reach the server.
          navigateFallbackDenylist: [/^\/api\//],
          runtimeCaching: [
            {
              // The tag/restriction choices are the same for everyone: show the saved copy
              // right away (works offline) and refresh it in the background.
              // Personal data (/api/me/..., /api/auth/...) is deliberately never cached,
              // so one person's data can't be shown to the next person on the same device.
              urlPattern: ({ url }) => url.pathname === '/api/preferences/options',
              handler: 'StaleWhileRevalidate',
              options: { cacheName: 'api-options' },
            },
            {
              // Receipt OCR files: saved the first time the scanner is used, so later scans
              // work offline. Their URLs change whenever their contents do, so a saved copy
              // never needs checking. Old versions are dropped once there are too many.
              urlPattern: ({ url }) => url.pathname.startsWith('/ocr/'),
              handler: 'CacheFirst',
              options: { cacheName: 'ocr-files', expiration: { maxEntries: 10 } },
            },
          ],
        },
      }),
    ],
    server: { proxy },
    // Same proxy for `npm run preview`, so the built app can reach the backend too.
    preview: { proxy },
  }
})