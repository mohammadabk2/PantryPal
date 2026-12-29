/**
 * Gets a receipt photo ready for text recognition: upright, and neither too big nor too small.
 *
 * Turning the photo black and white is left to Tesseract (Sauvola thresholding, set in
 * receiptReader.ts). On test receipts that beat doing it here, especially with shadows. Turning
 * it gray or adding contrast first made no clear difference.
 */

// Phone photos are 3000–4000 px wide, far more than Tesseract needs, and slower to read.
// Receipts are narrow, so a receipt filling the photo stays readable at this width.
// Tune with real receipts (R2).
const MAX_WIDTH = 1500
// Smaller photos (screenshots, photos shrunk by a chat app) have letters too small to read, so they
// are enlarged. On test receipts 264–576 px wide, this read 87% of the prices instead of 68%.
// Enlarging more (1000–2000 px) was slower and no better.
const MIN_WIDTH = 800
// Phones refuse very large canvases (iOS: about 16.7 million pixels). Stay well below.
const MAX_PIXELS = 12_000_000

export async function prepareReceiptImage(photo: Blob): Promise<HTMLCanvasElement> {
  // Browsers apply the photo's rotation (EXIF) here, so portrait photos stay upright.
  const bitmap = await createImageBitmap(photo)
  try {
    const width = Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, bitmap.width))
    const scale = Math.min(
      width / bitmap.width,
      Math.sqrt(MAX_PIXELS / (bitmap.width * bitmap.height)),
    )
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(bitmap.width * scale))
    canvas.height = Math.max(1, Math.round(bitmap.height * scale))
    const context = canvas.getContext('2d')
    if (!context) throw new Error('Canvas is not available')
    context.imageSmoothingQuality = 'high'
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    return canvas
  } finally {
    bitmap.close()
  }
}
