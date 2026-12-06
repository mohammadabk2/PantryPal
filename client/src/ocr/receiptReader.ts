/**
 * Reads the text of a receipt photo on the user's device with Tesseract (tesseract.js).
 * Nothing is sent to a server: the engine and language files are downloaded from our own
 * site (see ocrFiles in vite.config.ts) and the recognition runs in a background thread.
 *
 * Import this file with import() so tesseract.js loads only when the scanner is opened.
 */
import { createWorker, OEM, PSM } from 'tesseract.js'

/** What the reader is busy with: getting ready (downloading, starting) or reading a photo. */
export type ReaderStage = 'loading' | 'reading'

export interface ReceiptText {
  text: string
  /** Tesseract's own confidence in the result, 0–100. */
  confidence: number
  /** The photo in black and white, as Tesseract saw it (a data: URL), to show why a read failed. */
  seenImage: string | null
}

export interface ReceiptReader {
  read(image: HTMLCanvasElement): Promise<ReceiptText>
  terminate(): Promise<void>
}

// Hebrew first: most receipts are in Hebrew, with some English (brands, units).
const LANGUAGES = 'heb+eng'

export async function createReceiptReader(
  onProgress: (stage: ReaderStage, progress: number) => void,
): Promise<ReceiptReader> {
  const files = new URL(import.meta.env.BASE_URL + __OCR_DIR__, window.location.href).href
  const worker = await createWorker(LANGUAGES, OEM.LSTM_ONLY, {
    // Load the worker from its own URL (not a copy in memory), so the service worker can
    // serve it and the files it fetches from the offline cache.
    workerPath: `${files}worker.min.js`,
    workerBlobURL: false,
    corePath: files,
    langPath: files,
    // The service worker already keeps the files; don't store a second copy of the languages.
    cacheMethod: 'none',
    logger: ({ status, progress }) => {
      onProgress(status === 'recognizing text' ? 'reading' : 'loading', progress)
    },
  })

  // Chosen by testing on generated receipts (clean, photographed, heavy shadow).
  // Check again with real receipts (R2).
  await worker.setParameters({
    // Read the receipt as one block of lines. The automatic layout (the default) and
    // "single column" both split a receipt into a names column and a prices column, and
    // then drop most prices: they kept 2 of 14 numbers, this kept 13–15.
    tessedit_pageseg_mode: PSM.SINGLE_BLOCK,
    // Black and white by comparing each pixel with its surroundings (Sauvola), so shadows
    // don't black out part of the receipt. With a shadow: 98% of words read, against 33%
    // with the default (Otsu).
    thresholding_method: '2',
  })

  return {
    async read(image) {
      const { data } = await worker.recognize(image, {}, { text: true, imageBinary: true })
      return { text: data.text, confidence: data.confidence, seenImage: data.imageBinary }
    },
    async terminate() {
      await worker.terminate()
    },
  }
}
