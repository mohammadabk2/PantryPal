# Scanning a receipt

Reads the text of a receipt photo. For now it only shows the text; turning it into pantry items comes
later. The page is `client/src/pages/ScanReceipt.tsx`, and the reading is in `client/src/ocr/`.

**The photo never leaves the device.** Reading runs in the browser with Tesseract
([tesseract.js](https://github.com/naptha/tesseract.js)), in Hebrew and English.

## How it is used

1. On the pantry page, the user presses **Scan a receipt**.
2. They take a photo or choose one. The reader gets ready in the background meanwhile.
3. The page shows the text it found, how confident the reader is, and the black-and-white image it saw.

## Preparing the photo

| Step | Where | Why |
|---|---|---|
| Turn it upright | `prepareImage.ts` | Phones save photos sideways |
| Shrink to 1500 px wide | `prepareImage.ts` | Phone photos are far bigger than needed, and slow to read |
| Enlarge to 800 px wide | `prepareImage.ts` | In small images the letters are too small to read |
| Black and white | Tesseract (Sauvola) | Copes with shadows, as it compares each spot with its surroundings |

There is no separate grayscale step: it made no clear difference. On 32 generated receipt photos 264 to
576 px wide, enlarging found 87% of the prices instead of 68%. These numbers are from generated receipts,
so check them again with real ones.

## The reader's files

The reader and its Hebrew and English models (about 8 MB) come from our own site, not from another company's
server. They are downloaded when someone opens the scanner, not with the rest of the app, and the browser
keeps them for next time.

## Not done yet

- **Accuracy on real receipts** hasn't been measured. Mixed Hebrew and English lines sometimes lose a price.
- **Items:** the text isn't split into names, amounts and prices, or matched to ingredients.
