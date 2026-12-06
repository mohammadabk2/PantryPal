import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'
import { prepareReceiptImage } from '../ocr/prepareImage'
import type { ReceiptReader, ReceiptText } from '../ocr/receiptReader'
import '../styles/receipt.css'

type EngineState = 'loading' | 'ready' | 'failed'
type ScanState = 'idle' | 'preparing' | 'reading' | 'done'
type ScanErrorKey = 'receipt.errors.imageFailed' | 'receipt.errors.readFailed' | 'receipt.errors.engineFailed'

/** Reads a receipt photo on the device and shows its text. (Turning it into pantry items comes later.) */
function ScanReceipt() {
  const { t } = useTranslation()
  const [engine, setEngine] = useState<EngineState>('loading')
  const [engineAttempt, setEngineAttempt] = useState(0)
  const [scan, setScan] = useState<ScanState>('idle')
  const [readProgress, setReadProgress] = useState(0)
  const [result, setResult] = useState<ReceiptText | null>(null)
  const [error, setError] = useState<ScanErrorKey | null>(null)
  const reader = useRef<Promise<ReceiptReader> | null>(null)

  // Start the text reader as soon as the page opens: the first time, it downloads about 8 MB,
  // which can happen while the user is taking the photo.
  useEffect(() => {
    let active = true
    const loading = import('../ocr/receiptReader').then(({ createReceiptReader }) =>
      createReceiptReader((stage, progress) => {
        if (active && stage === 'reading') setReadProgress(progress)
      }),
    )
    reader.current = loading
    loading.then(
      () => active && setEngine('ready'),
      () => active && setEngine('failed'),
    )
    return () => {
      active = false
      reader.current = null
      loading.then((r) => r.terminate()).catch(() => {})
    }
  }, [engineAttempt])

  async function readPhoto(event: ChangeEvent<HTMLInputElement>) {
    const photo = event.target.files?.[0]
    event.target.value = '' // so choosing the same photo again still triggers a change
    if (!photo) return

    setError(null)
    setResult(null)
    setReadProgress(0)
    setScan('preparing')

    let image: HTMLCanvasElement
    try {
      image = await prepareReceiptImage(photo)
    } catch {
      setError('receipt.errors.imageFailed')
      setScan('idle')
      return
    }

    let readyReader: ReceiptReader
    try {
      if (!reader.current) throw new Error('Reader closed')
      readyReader = await reader.current
    } catch {
      setError('receipt.errors.engineFailed')
      setScan('idle')
      return
    }

    setScan('reading')
    try {
      setResult(await readyReader.read(image))
      setScan('done')
    } catch {
      setError('receipt.errors.readFailed')
      setScan('idle')
    }
  }

  const busy = scan === 'preparing' || scan === 'reading'
  const lines = result ? result.text.split('\n').filter((line) => line.trim()) : []

  return (
    <>
      <LanguageSwitcher />
      <main className="pantry-page">
        <header className="pantry-header">
          <h1 className="pantry-title">{t('receipt.title')}</h1>
          <Link className="pantry-back-link" to="/pantry">
            {t('receipt.backToPantry')}
          </Link>
        </header>

        <section className="pantry-panel" aria-labelledby="receipt-photo-title">
          <h2 id="receipt-photo-title">{t('receipt.photoTitle')}</h2>
          <p className="receipt-privacy">{t('receipt.privacy')}</p>

          <div className="receipt-actions">
            {/* capture="environment" opens the back camera on phones; the other input opens the gallery. */}
            <label className={`btn${busy ? ' is-disabled' : ''}`}>
              {t('receipt.takePhoto')}
              <input
                className="visually-hidden"
                type="file"
                accept="image/*"
                capture="environment"
                disabled={busy}
                onChange={(event) => void readPhoto(event)}
              />
            </label>
            <label className={`btn btn-secondary${busy ? ' is-disabled' : ''}`}>
              {t('receipt.choosePhoto')}
              <input
                className="visually-hidden"
                type="file"
                accept="image/*"
                disabled={busy}
                onChange={(event) => void readPhoto(event)}
              />
            </label>
          </div>
          <p className="field-hint">{t('receipt.tips')}</p>

          <div role="status" aria-live="polite">
            {engine === 'loading' && !busy && <p className="field-hint">{t('receipt.engineLoading')}</p>}
            {scan === 'preparing' && <p>{t('receipt.preparing')}</p>}
            {scan === 'reading' && (
              <p className="receipt-progress">
                <span>{t('receipt.reading')}</span>
                <progress max={1} value={readProgress} />
              </p>
            )}
          </div>

          {engine === 'failed' && (
            <div className="receipt-engine-failed">
              <p className="form-error" role="alert">{t('receipt.errors.engineFailed')}</p>
              <button className="btn btn-secondary" type="button"                 onClick={() => {
                  setEngine('loading')
                  setEngineAttempt((n) => n + 1)
                }}
              >
                {t('receipt.retry')}
              </button>
            </div>
          )}
          {error && error !== 'receipt.errors.engineFailed' && (
            <p className="form-error" role="alert">{t(error)}</p>
          )}
        </section>

        {result && (
          <section className="pantry-panel" aria-labelledby="receipt-text-title">
            <h2 id="receipt-text-title">{t('receipt.textTitle')}</h2>
            <p className="field-hint">
              {t('receipt.confidence', { percent: Math.round(result.confidence) })}
            </p>
            {lines.length === 0 ? (
              <p>{t('receipt.noText')}</p>
            ) : (
              <div className="receipt-text">
                {/* dir="auto": each line runs right-to-left or left-to-right by its own first letters. */}
                {lines.map((line, index) => (
                  <p key={index} dir="auto">
                    {line}
                  </p>
                ))}
              </div>
            )}
            {result.seenImage && (
              <details className="receipt-cleaned">
                <summary>{t('receipt.showCleaned')}</summary>
                <img src={result.seenImage} alt={t('receipt.cleanedAlt')} />
              </details>
            )}
          </section>
        )}
      </main>
    </>
  )
}

export default ScanReceipt
