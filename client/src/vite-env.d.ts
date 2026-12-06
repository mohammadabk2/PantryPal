/// <reference types="vite/client" />

// Variables from client/.env that the app reads. Only VITE_* ones reach the browser.
interface ImportMetaEnv {
  readonly VITE_API_URL: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

// Set in vite.config.ts: the folder the receipt OCR files are served from, e.g. "ocr/1a2b3c4d5e/".
declare const __OCR_DIR__: string
