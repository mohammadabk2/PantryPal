import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'
import { getPreferenceOptions, getPreferences, setDietaryRestrictions } from '../api/preferences'
import en from '../locales/en/translation.json'
import '../styles/diet.css'

type RestrictionKey = keyof typeof en.restrictions

/** Where the user picks their dietary restrictions. */
function Diet() {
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
      <LanguageSwitcher />
      <main className="diet-page">
        <header className="diet-header">
          <h1 className="diet-title">{t('diet.title')}</h1>
          <Link className="diet-link" to="/">
            {t('diet.backHome')}
          </Link>
        </header>

        {loadFailed ? (
          <div className="diet-actions">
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
              {t('diet.retry')}
            </button>
          </div>
        ) : options === null ? (
          <p role="status">{t('common.loading')}</p>
        ) : (
          <form className="diet-form" onSubmit={(event) => void save(event)}>
            <fieldset className="diet-options" disabled={status === 'saving'}>
              <legend>{t('diet.question')}</legend>
              {options.map((restriction) => (
                <label key={restriction} className="diet-option">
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

            <div className="diet-actions">
              <button className="btn" type="submit" disabled={status === 'saving'}>
                {status === 'saving' ? t('diet.saving') : t('diet.save')}
              </button>
              <Link className="diet-link" to="/recipes">
                {t('diet.seeRecipes')}
              </Link>
            </div>

            {status === 'saveFailed' && (
              <p className="form-error" role="alert">
                {t('diet.saveFailed')}
              </p>
            )}
            <p className="diet-saved" role="status">
              {status === 'saved' && t('diet.saved')}
            </p>
          </form>
        )}
      </main>
    </>
  )
}

export default Diet
