import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import { getPreferenceOptions, getPreferences, setDietaryRestrictions } from '../api/preferences'
import en from '../locales/en/translation.json'

type RestrictionKey = keyof typeof en.restrictions

/** Where the user picks their dietary restrictions (part of the settings page). */
function DietForm() {
  const { t } = useTranslation()
  const [options, setOptions] = useState<string[] | null>(null)
  const [selected, setSelected] = useState(new Set<string>())
  const [status, setStatus] = useState<'idle' | 'saving' | 'saved' | 'saveFailed'>('idle')
  const [loadFailed, setLoadFailed] = useState(false)
  const [attempt, setAttempt] = useState(0) // bump to retry loading

  useEffect(() => {
    let cancelled = false
    // Show the form only once both have loaded: saving replaces the whole list, so a form
    // that's missing the user's current choices would erase them.
    Promise.all([getPreferenceOptions(), getPreferences()])
      .then(([available, preferences]) => {
        if (cancelled) return
        // The options can come from an older offline copy; never hide a choice the user has.
        const current = preferences.dietary_restrictions
        setOptions([...new Set([...available.dietary_restrictions, ...current])])
        setSelected(new Set(current))
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [attempt])

  // A restriction the client has no translation for yet still shows, as readable text.
  const label = (restriction: string) =>
    restriction in en.restrictions
      ? t(`restrictions.${restriction as RestrictionKey}`)
      : restriction.replaceAll('_', ' ')

  function toggle(restriction: string) {
    const next = new Set(selected)
    if (next.has(restriction)) next.delete(restriction)
    else next.add(restriction)
    setSelected(next)
    setStatus('idle')
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setStatus('saving')
    try {
      const { restrictions } = await setDietaryRestrictions([...selected])
      setSelected(new Set(restrictions))
      setStatus('saved')
    } catch {
      setStatus('saveFailed')
    }
  }

  return (
    <>
      {loadFailed ? (
        <div className="settings-actions">
          <p className="form-error" role="alert">
            {t('diet.loadFailed')}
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
      ) : options === null ? (
        <p role="status">{t('common.loading')}</p>
      ) : (
        <form className="settings-form" onSubmit={(event) => void save(event)}>
          <fieldset className="settings-fieldset" disabled={status === 'saving'}>
            <legend>{t('diet.question')}</legend>
            {options.map((restriction) => (
              <label key={restriction} className="settings-option">
                <input
                  type="checkbox"
                  checked={selected.has(restriction)}
                  onChange={() => toggle(restriction)}
                />
                {label(restriction)}
              </label>
            ))}
          </fieldset>

          <p className="field-hint">{t('diet.hint')}</p>
          <p className="field-hint">{t('recipe.checkLabels')}</p>

          <div className="settings-actions">
            <button className="btn" type="submit" disabled={status === 'saving'}>
              {status === 'saving' ? t('settings.saving') : t('diet.save')}
            </button>
            <Link className="settings-link" to="/recipes">
              {t('diet.seeRecipes')}
            </Link>
          </div>

          {status === 'saveFailed' && (
            <p className="form-error" role="alert">
              {t('diet.saveFailed')}
            </p>
          )}
          <p className="settings-saved" role="status">
            {status === 'saved' && t('diet.saved')}
          </p>
        </form>
      )}
    </>
  )
}

export default DietForm
