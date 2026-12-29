import { useState } from 'react'
import { useTranslation } from 'react-i18next'

const KEEP_DAYS = [3, 7, 14, 30] as const

interface Props {
  name: string
  busy: boolean
  onRemove: () => void
  onKeep: (days: number) => void
}

/** The two answers for a pantry item that's probably gone: remove it, or keep it for longer. */
function ReviewActions({ name, busy, onRemove, onKeep }: Props) {
  const { t } = useTranslation()
  const [days, setDays] = useState<(typeof KEEP_DAYS)[number]>(KEEP_DAYS[0])

  return (
    <>
      <button className="btn" type="button" disabled={busy} onClick={onRemove}>
        {t('pantry.review.remove')}
      </button>
      <div className="pantry-review-keep">
        <button
          className="btn btn-secondary"
          type="button"
          disabled={busy}
          onClick={() => onKeep(days)}
        >
          {t('pantry.review.keep')}
        </button>
        <select
          className="input"
          aria-label={t('pantry.review.keepFor', { name })}
          disabled={busy}
          value={days}
          onChange={(event) => setDays(Number(event.target.value) as typeof days)}
        >
          {KEEP_DAYS.map((option) => (
            <option key={option} value={option}>
              {t(`pantry.review.days${option}`)}
            </option>
          ))}
        </select>
      </div>
    </>
  )
}

export default ReviewActions
