import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { Recipe, SwapChoices } from '../api/recipes'
import {
  addMissingToList,
  getMissingIngredients,
  type MissingIngredient,
  type ShoppingListItem,
} from '../api/shoppingList'
import { formatQuantity } from '../utils/formatQuantity'
import '../styles/missingIngredientsModal.css'

const MIN_SERVINGS = 1
const MAX_SERVINGS = 50

interface MissingIngredientsModalProps {
  recipe: Pick<Recipe, 'id' | 'title' | 'servings'>
  /** The user's picked swaps: substitutes are listed instead of what breaks their diet. */
  swaps: SwapChoices
  /** Called after the items were added, with the items added or increased. */
  onAdded: (items: ShoppingListItem[]) => void
  /** Closes the modal. Not called while adding. */
  onClose: () => void
}

/**
 * Before adding a recipe's missing ingredients to the shopping list: pick the servings, see
 * what the pantry lacks for them, and untick what the user doesn't want to buy.
 * Render it only while it is open.
 */
function MissingIngredientsModal({ recipe, swaps, onAdded, onClose }: MissingIngredientsModalProps) {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? 'en'
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [servings, setServings] = useState(recipe.servings)
  const [missing, setMissing] = useState<MissingIngredient[] | null>(null) // null while loading
  const [loadFailed, setLoadFailed] = useState(false)
  const [attempt, setAttempt] = useState(0) // bump to load again
  // What the user unticked. Kept by ingredient, so changing the servings doesn't tick them again.
  const [unticked, setUnticked] = useState<Set<string>>(new Set())
  const [submitting, setSubmitting] = useState(false)
  const [submitFailed, setSubmitFailed] = useState(false)

  // showModal() gives focus trapping, Escape and the backdrop.
  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) dialog.showModal()
    return () => dialog?.close()
  }, [])

  // The amounts depend on the servings and the pantry, so the server works them out.
  useEffect(() => {
    let cancelled = false
    getMissingIngredients(recipe.id, servings, lang, swaps)
      .then((found) => {
        if (cancelled) return
        setMissing(found)
        setLoadFailed(false)
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [recipe.id, servings, lang, swaps, attempt])

  const chosen = (missing ?? []).filter((m) => !unticked.has(m.ingredient.id))
  const busy = submitting || missing === null

  function changeServings(delta: number) {
    setServings((current) => Math.min(MAX_SERVINGS, Math.max(MIN_SERVINGS, current + delta)))
    setMissing(null)
    setSubmitFailed(false)
  }

  function toggle(id: string) {
    setUnticked((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function close() {
    if (!submitting) onClose()
  }

  async function confirm() {
    setSubmitting(true)
    setSubmitFailed(false)
    try {
      const added = await addMissingToList(
        recipe.id,
        servings,
        chosen.map((m) => m.ingredient.id),
        lang,
        swaps,
      )
      onAdded(added)
    } catch {
      setSubmitFailed(true)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="missing-modal"
      aria-labelledby="missing-modal-title"
      aria-busy={busy}
      // Escape: let React decide, so it can't close while adding.
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      // A click on the backdrop lands on the <dialog> itself.
      onClick={(event) => {
        if (event.target === event.currentTarget) close()
      }}
    >
      <div>
        <h2 id="missing-modal-title" className="missing-modal-title">
          {t('missing.title')}
        </h2>
        <p className="missing-modal-recipe">{recipe.title}</p>
      </div>

      <div className="missing-servings" role="group" aria-labelledby="missing-servings-label">
        <span id="missing-servings-label">{t('missing.servingsLabel')}</span>
        <div className="missing-stepper">
          <button
            className="btn btn-secondary missing-stepper-btn"
            type="button"
            aria-label={t('missing.fewer')}
            disabled={submitting || servings <= MIN_SERVINGS}
            onClick={() => changeServings(-1)}
          >
            −
          </button>
          <output className="missing-stepper-value" aria-live="polite">
            {servings}
          </output>
          <button
            className="btn btn-secondary missing-stepper-btn"
            type="button"
            aria-label={t('missing.more')}
            disabled={submitting || servings >= MAX_SERVINGS}
            onClick={() => changeServings(1)}
          >
            +
          </button>
        </div>
      </div>

      <section className="missing-list-section" aria-labelledby="missing-list-title">
        <h3 id="missing-list-title" className="missing-modal-subtitle">
          {t('missing.listTitle')}
        </h3>
        {loadFailed ? (
          <div className="missing-state">
            <p className="form-error" role="alert">
              {t('missing.loadFailed')}
            </p>
            <button
              className="btn btn-secondary"
              type="button"
              onClick={() => {
                setLoadFailed(false)
                setMissing(null)
                setAttempt((current) => current + 1)
              }}
            >
              {t('missing.retry')}
            </button>
          </div>
        ) : missing === null ? (
          <p className="missing-state" role="status">
            {t('missing.loading')}
          </p>
        ) : missing.length === 0 ? (
          <p className="missing-state missing-state-good">{t('missing.nothingMissing')}</p>
        ) : (
          <>
            <p className="field-hint">{t('missing.untickHint')}</p>
            <ul className="missing-list">
              {missing.map((m) => {
                const id = `missing-${m.ingredient.id}`
                return (
                  <li key={m.ingredient.id} className="missing-row">
                    <input
                      id={id}
                      className="missing-checkbox"
                      type="checkbox"
                      checked={!unticked.has(m.ingredient.id)}
                      disabled={submitting}
                      onChange={() => toggle(m.ingredient.id)}
                    />
                    <label htmlFor={id} className="missing-row-text">
                      <span className="missing-row-name">{m.ingredient.name}</span>
                      <span className="missing-row-amount">
                        {m.quantity !== null && m.unit !== null
                          ? `${formatQuantity(m.quantity)} ${t(`units.${m.unit}`)}`
                          : t('missing.anyAmount')}
                      </span>
                    </label>
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </section>

      {submitting && (
        <p className="field-hint" role="status">
          {t('missing.adding')}
        </p>
      )}
      {submitFailed && (
        <p className="form-error" role="alert">
          {t('missing.addFailed')}
        </p>
      )}

      <div className="missing-actions">
        <button className="btn btn-secondary" type="button" disabled={submitting} onClick={close}>
          {missing?.length === 0 ? t('missing.close') : t('missing.cancel')}
        </button>
        {missing !== null && missing.length > 0 && (
          <button
            className="btn"
            type="button"
            disabled={busy || chosen.length === 0}
            onClick={() => void confirm()}
          >
            {submitting ? t('missing.adding') : t('missing.add', { count: chosen.length })}
          </button>
        )}
      </div>
    </dialog>
  )
}

export default MissingIngredientsModal
