import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  getPreferenceOptions,
  getPreferences,
  resetFeatureWeight,
  resetFeatureWeights,
  setFeatureWeight,
  type FeatureWeightOptions,
} from '../api/preferences'
import { FEATURES, type Feature } from '../api/recipes'

type Weights = Record<Feature, number>
// What's running: nothing, saving the sliders, resetting everything, or resetting one factor.
type Busy = null | 'save' | 'resetAll' | Feature
type Message = null | 'saved' | 'saveFailed' | 'resetDone' | 'resetFailed'

// Differences smaller than this count as "the default" (learned weights are never exactly equal).
const SAME = 0.05

function differs(weight: number, fallback: number) {
  return Math.abs(weight - fallback) > 1e-6
}

/**
 * What the app has learned from the user's cooking: each factor's weight against its default,
 * a reset per factor and for all, and sliders (folded away) to set them by hand.
 */
function LearnedWeights() {
  const { t } = useTranslation()
  const [options, setOptions] = useState<FeatureWeightOptions | null>(null)
  const [weights, setWeights] = useState<Weights | null>(null) // what the server has
  const [draft, setDraft] = useState<Weights | null>(null) // the sliders
  const [busy, setBusy] = useState<Busy>(null)
  const [message, setMessage] = useState<Message>(null)
  const [confirming, setConfirming] = useState(false)
  const [loadFailed, setLoadFailed] = useState(false)
  const [attempt, setAttempt] = useState(0) // bump to retry loading

  useEffect(() => {
    let cancelled = false
    Promise.all([getPreferenceOptions(), getPreferences()])
      .then(([opts, preferences]) => {
        if (cancelled) return
        setOptions(opts.feature_weights)
        setWeights(preferences.feature_weights)
        setDraft(preferences.feature_weights)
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
          {t('settings.learned.loadFailed')}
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

  if (!options || !weights || !draft) return <p role="status">{t('common.loading')}</p>

  const { defaults, min, max } = options
  const current = weights
  const learnedAny = FEATURES.some((f) => differs(current[f], defaults[f]))
  const changed = FEATURES.filter((f) => differs(draft[f], current[f]))

  /** Run a request; on success apply `next` as the server's weights (and the sliders). */
  async function run(what: Busy, request: () => Promise<unknown>, next: Weights, done: Message, failed: Message) {
    setBusy(what)
    setMessage(null)
    try {
      await request()
      setWeights(next)
      setDraft(next)
      setMessage(done)
      setConfirming(false)
    } catch {
      setMessage(failed)
    } finally {
      setBusy(null)
    }
  }

  function resetOne(feature: Feature) {
    void run(
      feature,
      () => resetFeatureWeight(feature),
      { ...current, [feature]: defaults[feature] },
      'resetDone',
      'resetFailed',
    )
  }

  function resetAll() {
    void run('resetAll', resetFeatureWeights, { ...defaults }, 'resetDone', 'resetFailed')
  }

  function save() {
    const sent = { ...draft! }
    void run(
      'save',
      () => Promise.all(changed.map((f) => setFeatureWeight(f, sent[f]))),
      sent,
      'saved',
      'saveFailed',
    )
  }

  function level(feature: Feature) {
    const diff = current[feature] - defaults[feature]
    if (diff >= SAME) return t('settings.learned.more')
    if (diff <= -SAME) return t('settings.learned.less')
    return t('settings.learned.same')
  }

  const percent = (weight: number) => `${((weight - min) / (max - min)) * 100}%`

  return (
    <div className="settings-form">
      <p>{t('settings.learned.intro')}</p>
      {!learnedAny && <p className="field-hint">{t('settings.learned.nothingYet')}</p>}

      <ul className="learned-list">
        {FEATURES.map((feature) => (
          <li key={feature} className="learned-row">
            <div className="learned-head">
              <span className="learned-name">{t(`settings.learned.feature.${feature}`)}</span>
              <span className="learned-level">{level(feature)}</span>
            </div>
            {/* The text above says the same thing; the bar is just a picture of it. */}
            <div className="learned-bar" aria-hidden="true">
              <span className="learned-bar-fill" style={{ inlineSize: percent(current[feature]) }} />
              <span className="learned-bar-default" style={{ insetInlineStart: percent(defaults[feature]) }} />
            </div>
            <div className="learned-foot">
              <span className="field-hint">
                {t('settings.learned.value', {
                  weight: current[feature].toFixed(1),
                  default: defaults[feature].toFixed(1),
                })}
              </span>
              {differs(current[feature], defaults[feature]) && (
                <button
                  className="btn btn-secondary btn-small"
                  type="button"
                  disabled={busy !== null}
                  aria-label={t('settings.learned.resetOneLabel', {
                    feature: t(`settings.learned.feature.${feature}`),
                  })}
                  onClick={() => resetOne(feature)}
                >
                  {busy === feature ? t('settings.saving') : t('settings.learned.resetOne')}
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>

      <details className="learned-adjust">
        <summary>{t('settings.learned.adjust')}</summary>
        <p className="field-hint">{t('settings.learned.adjustHint')}</p>
        <fieldset className="settings-fieldset learned-sliders" disabled={busy !== null}>
          {FEATURES.map((feature) => (
            <label key={feature} className="learned-slider">
              <span>{t(`settings.learned.feature.${feature}`)}</span>
              <input
                type="range"
                min={min}
                max={max}
                step={0.1}
                value={draft[feature]}
                onChange={(e) => {
                  setDraft({ ...draft, [feature]: Number(e.target.value) })
                  setMessage(null)
                }}
              />
              <output>{draft[feature].toFixed(1)}</output>
            </label>
          ))}
        </fieldset>
        <div className="settings-actions">
          <button
            className="btn"
            type="button"
            disabled={busy !== null || changed.length === 0}
            onClick={save}
          >
            {busy === 'save' ? t('settings.saving') : t('settings.learned.save')}
          </button>
          {changed.length > 0 && (
            <button
              className="btn btn-secondary"
              type="button"
              disabled={busy !== null}
              onClick={() => setDraft(current)}
            >
              {t('settings.cancel')}
            </button>
          )}
        </div>
      </details>

      {learnedAny && !confirming && (
        <div className="settings-actions">
          <button
            className="btn btn-secondary"
            type="button"
            disabled={busy !== null}
            onClick={() => {
              setConfirming(true)
              setMessage(null)
            }}
          >
            {t('settings.learned.resetAll')}
          </button>
        </div>
      )}

      {confirming && (
        <div className="settings-confirm" role="group" aria-labelledby="learned-reset-question">
          <p id="learned-reset-question">{t('settings.learned.resetAllQuestion')}</p>
          <div className="settings-actions">
            <button className="btn btn-danger" type="button" disabled={busy !== null} onClick={resetAll}>
              {busy === 'resetAll' ? t('settings.saving') : t('settings.learned.resetAllConfirm')}
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              autoFocus
              disabled={busy !== null}
              onClick={() => setConfirming(false)}
            >
              {t('settings.cancel')}
            </button>
          </div>
        </div>
      )}

      {(message === 'saveFailed' || message === 'resetFailed') && (
        <p className="form-error" role="alert">
          {t(`settings.learned.${message}`)}
        </p>
      )}
      <p className="settings-saved" role="status">
        {message === 'saved' && t('settings.learned.saved')}
        {message === 'resetDone' && t('settings.learned.resetDone')}
      </p>
    </div>
  )
}

export default LearnedWeights
