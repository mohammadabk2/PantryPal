import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getPreferences, likedTags, resetTastes, saveLikedTags } from '../api/preferences'
import TagPicker from './TagPicker'

type Status = 'idle' | 'saving' | 'saved' | 'saveFailed' | 'resetting' | 'reset' | 'resetFailed'

/**
 * Change the tags the user likes, or clear everything the app knows about their taste.
 * `onReset` runs after a reset, which also clears the learned feature weights.
 */
function TasteSettings({ labelledBy, onReset }: { labelledBy: string; onReset?: () => void }) {
  const { t } = useTranslation()
  // What the server has; null until loaded.
  const [saved, setSaved] = useState<Set<string> | null>(null)
  const [selected, setSelected] = useState(new Set<string>())
  const [status, setStatus] = useState<Status>('idle')
  const [confirming, setConfirming] = useState(false)
  const [loadFailed, setLoadFailed] = useState(false)
  const [attempt, setAttempt] = useState(0) // bump to retry loading

  useEffect(() => {
    let cancelled = false
    getPreferences()
      .then((preferences) => {
        if (cancelled) return
        const liked = likedTags(preferences)
        setSaved(liked)
        setSelected(liked)
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [attempt])

  if (loadFailed) {
    return (
      <div className="settings-actions">
        <p className="form-error" role="alert">
          {t('settings.tastes.loadFailed')}
        </p>
        <button
          className="btn btn-secondary"
          type="button"
          onClick={() => {
            setLoadFailed(false)
            setAttempt((current) => current + 1)
          }}
        >
          {t('settings.retry')}
        </button>
      </div>
    )
  }

  if (!saved) return <p role="status">{t('common.loading')}</p>

  const before = saved
  const busy = status === 'saving' || status === 'resetting'

  async function save() {
    setStatus('saving')
    try {
      await saveLikedTags(before, selected)
      setSaved(selected)
      setStatus('saved')
    } catch {
      // Some tags may have been saved. `before` stays as it was, so trying again resends all.
      setStatus('saveFailed')
    }
  }

  async function reset() {
    setStatus('resetting')
    try {
      await resetTastes()
      setSaved(new Set())
      setSelected(new Set())
      setStatus('reset')
      setConfirming(false)
      onReset?.()
    } catch {
      setStatus('resetFailed')
    }
  }

  return (
    <div className="settings-form">
      {/* Nothing can be changed while a request is running. */}
      <fieldset className="settings-fieldset" disabled={busy}>
        <TagPicker
          value={selected}
          onChange={(next) => {
            setSelected(next)
            setStatus('idle')
          }}
          labelledBy={labelledBy}
        />
      </fieldset>

      <div className="settings-actions">
        <button className="btn" type="button" disabled={busy} onClick={() => void save()}>
          {status === 'saving' ? t('settings.saving') : t('settings.tastes.save')}
        </button>
        {!confirming && (
          <button
            className="btn btn-secondary"
            type="button"
            disabled={busy}
            onClick={() => {
              setConfirming(true)
              setStatus('idle')
            }}
          >
            {t('settings.tastes.reset')}
          </button>
        )}
      </div>

      {confirming && (
        <div className="settings-confirm" role="group" aria-labelledby="reset-question">
          <p id="reset-question">{t('settings.tastes.resetQuestion')}</p>
          <div className="settings-actions">
            <button
              className="btn btn-danger"
              type="button"
              disabled={busy}
              onClick={() => void reset()}
            >
              {status === 'resetting' ? t('settings.saving') : t('settings.tastes.resetConfirm')}
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              autoFocus
              disabled={busy}
              onClick={() => {
                setConfirming(false)
                setStatus('idle')
              }}
            >
              {t('settings.cancel')}
            </button>
          </div>
        </div>
      )}

      {(status === 'saveFailed' || status === 'resetFailed') && (
        <p className="form-error" role="alert">
          {t(`settings.tastes.${status}`)}
        </p>
      )}
      <p className="settings-saved" role="status">
        {status === 'saved' && t('settings.tastes.saved')}
        {status === 'reset' && t('settings.tastes.resetDone')}
      </p>
    </div>
  )
}

export default TasteSettings
