import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api/client'
import type { Recipe, RecipeIngredient, SwapOption } from '../api/recipes'
import '../styles/cookRecipeModal.css'

const MIN_SERVINGS = 1
const MAX_SERVINGS = 50

interface CookRecipeModalProps {
  recipe: Recipe
  /** The substitute used instead of an ingredient, if it breaks the user's diet. */
  swapFor: (item: RecipeIngredient) => SwapOption | undefined
  /** Updates the pantry for this many servings. Reject to show an error and keep the modal open. */
  onConfirm: (servings: number) => Promise<void>
  /** Closes the modal. Not called while confirming. */
  onClose: () => void
}

/**
 * "I made this recipe": pick how many servings were made and see how much of each
 * ingredient will be taken from the pantry. Render it only while it is open.
 */
function CookRecipeModal({ recipe, swapFor, onConfirm, onClose }: CookRecipeModalProps) {
  const { t } = useTranslation()
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [servings, setServings] = useState(recipe.servings)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // showModal() gives us focus trapping, Escape and the backdrop for free.
  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) dialog.showModal()
    return () => dialog?.close()
  }, [])

  const factor = servings / recipe.servings

  function changeServings(delta: number) {
    setServings((current) => Math.min(MAX_SERVINGS, Math.max(MIN_SERVINGS, current + delta)))
    setError(null)
  }

  function close() {
    if (!submitting) onClose()
  }

  async function confirm() {
    setSubmitting(true)
    setError(null)
    try {
      await onConfirm(servings)
    } catch (err: unknown) {
      setError(
        err instanceof ApiError && err.status === 0 ? t('cook.offline') : t('cook.failed'),
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="cook-modal"
      aria-labelledby="cook-modal-title"
      aria-busy={submitting}
      // Escape: let React decide, so it can't close while saving.
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      // A click on the backdrop lands on the <dialog> itself.
      onClick={(event) => {
        if (event.target === event.currentTarget) close()
      }}
    >
      <h2 id="cook-modal-title" className="cook-modal-title">
        {t('cook.title', { title: recipe.title })}
      </h2>

      <div className="cook-servings" role="group" aria-labelledby="cook-servings-label">
        <span id="cook-servings-label">{t('cook.servingsLabel')}</span>
        <div className="cook-stepper">
          <button
            className="btn btn-secondary cook-stepper-btn"
            type="button"
            aria-label={t('cook.fewer')}
            disabled={submitting || servings <= MIN_SERVINGS}
            onClick={() => changeServings(-1)}
          >
            −
          </button>
          <output className="cook-stepper-value" aria-live="polite">
            {servings}
          </output>
          <button
            className="btn btn-secondary cook-stepper-btn"
            type="button"
            aria-label={t('cook.more')}
            disabled={submitting || servings >= MAX_SERVINGS}
            onClick={() => changeServings(1)}
          >
            +
          </button>
        </div>
      </div>

      <section aria-labelledby="cook-ingredients">
        <h3 id="cook-ingredients" className="cook-modal-subtitle">
          {t('cook.willUse')}
        </h3>
        <ul className="cook-ingredients">
          {recipe.ingredients.map((item) => (
            <CookIngredientRow key={item.ingredient.id} item={item} swap={swapFor(item)} factor={factor} />
          ))}
        </ul>
      </section>

      {submitting && (
        <p className="field-hint" role="status">
          {t('cook.saving')}
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      <div className="cook-actions">
        <button className="btn btn-secondary" type="button" disabled={submitting} onClick={close}>
          {t('cook.cancel')}
        </button>
        <button className="btn" type="button" disabled={submitting} onClick={() => void confirm()}>
          {submitting ? t('cook.saving') : t('cook.confirm')}
        </button>
      </div>
    </dialog>
  )
}

interface CookIngredientRowProps {
  item: RecipeIngredient
  swap?: SwapOption
  factor: number
}

function CookIngredientRow({ item, swap, factor }: CookIngredientRowProps) {
  const { t } = useTranslation()
  const used = swap ?? item // what is taken from the pantry

  let amount = t('recipe.toTaste')
  if (used.quantity !== null) {
    const text = formatQuantity(Number(used.quantity) * factor)
    amount = used.unit ? `${text} ${t(`units.${used.unit}`)}` : text
  }
  // Nothing to take from the pantry for these.
  const notInPantry = used.status === 'missing' || used.status === 'staple'

  return (
    <li className="cook-ingredient">
      <span className="recipe-ingredient-name">
        {used.ingredient.name}
        {swap && <span className="field-hint"> · {t('swaps.insteadOf', { name: item.ingredient.name })}</span>}
        {item.optional && <span className="field-hint"> · {t('recipe.optional')}</span>}
      </span>
      <span>
        {amount}
        {notInPantry && <span className="field-hint"> · {t(`recipe.status.${used.status}`)}</span>}
      </span>
    </li>
  )
}

/** 133.3333 -> "133.33"; never rounds a small amount down to "0". Digits stay 0-9, like the rest of the app. */
function formatQuantity(value: number) {
  return value >= 0.01 ? String(Math.round(value * 100) / 100) : String(value)
}

export default CookRecipeModal
