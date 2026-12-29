import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import CookRecipeModal from '../components/CookRecipeModal'
import LanguageSwitcher from '../components/LanguageSwitcher'
import MissingIngredientsModal from '../components/MissingIngredientsModal'
import SwapSuggestions from '../components/SwapSuggestions'
import { ApiError } from '../api/client'
import {
  cookRecipe,
  deleteRating,
  getRecipe,
  getRecipeSwaps,
  rateRecipe,
  type CookResult,
  type Recipe,
  type RecipeIngredient,
  type RecipeSwaps,
  type SwapChoices,
  type SwapOption,
} from '../api/recipes'
import { chosenOption, formatAmount } from '../utils/swaps'
import { useTagLabel } from '../i18n/useTagLabel'
import { formatDay } from '../utils/formatDate'
import '../styles/recipes.css'

const STARS = [1, 2, 3, 4, 5]

/** /recipes/:id. Keyed by id, so opening another recipe starts from a clean state. */
function RecipeDetail() {
  const { id = '' } = useParams()
  return (
    <>
      <LanguageSwitcher />
      <main className="recipes-page">
        <RecipeContent key={id} id={id} />
      </main>
    </>
  )
}

function RecipeContent({ id }: { id: string }) {
  const { t, i18n } = useTranslation()
  const tagLabel = useTagLabel()
  const lang = i18n.resolvedLanguage ?? 'en'
  const [recipe, setRecipe] = useState<Recipe | null>(null)
  const [error, setError] = useState<'notFound' | 'loadFailed' | null>(null)
  const [attempt, setAttempt] = useState(0) // bump to load again
  const [saving, setSaving] = useState(false)
  const [ratingFailed, setRatingFailed] = useState(false)
  const [shopping, setShopping] = useState(false) // the missing-ingredients window is open
  const [addedToList, setAddedToList] = useState(false)
  const [cooking, setCooking] = useState(false) // the "I made this recipe" modal is open
  // The last "I made this recipe", and the language its ingredient names are in.
  const [cooked, setCooked] = useState<{ result: CookResult; lang: string } | null>(null)
  // Ingredient swaps, for a recipe that doesn't fit the user's diet. Original slug -> picked substitute.
  const [swapChoices, setSwapChoices] = useState<SwapChoices>({})
  // Kept with the request it answers, so "checking" is just "the last answer is for other choices".
  const [swapResult, setSwapResult] = useState<{ key: string; swaps: RecipeSwaps } | null>(null)
  const [swapsFailed, setSwapsFailed] = useState(false)
  const [swapsAttempt, setSwapsAttempt] = useState(0)

  useEffect(() => {
    let cancelled = false
    getRecipe(id, lang)
      .then((loaded) => {
        if (cancelled) return
        setRecipe(loaded)
        setError(null)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        // 422: the id in the URL isn't a valid id.
        const missing = err instanceof ApiError && (err.status === 404 || err.status === 422)
        setError(missing ? 'notFound' : 'loadFailed')
      })
    return () => {
      cancelled = true
    }
  }, [id, lang, attempt])

  const needsSwaps = (recipe?.broken_restrictions.length ?? 0) > 0
  const swapKey = JSON.stringify([lang, Object.entries(swapChoices).sort()])
  useEffect(() => {
    if (!needsSwaps) return
    let cancelled = false
    getRecipeSwaps(id, lang, swapChoices)
      .then((swaps) => {
        if (cancelled) return
        setSwapResult({ key: swapKey, swaps })
        setSwapsFailed(false)
      })
      .catch(() => {
        if (!cancelled) setSwapsFailed(true)
      })
    return () => {
      cancelled = true
    }
    // swapKey stands for lang and swapChoices. `attempt`: the pantry changed (cooked), so the
    // substitutes' statuses did too.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, needsSwaps, swapKey, swapsAttempt, attempt])

  async function saveRating(rating: number | null) {
    setSaving(true)
    setRatingFailed(false)
    try {
      if (rating === null) await deleteRating(id)
      else await rateRecipe(id, rating)
      // Show it right away; loading again brings the new average.
      setRecipe((r) => r && { ...r, rating: { ...r.rating, mine: rating } })
      setAttempt((current) => current + 1)
    } catch {
      setRatingFailed(true)
    } finally {
      setSaving(false)
    }
  }

  // Errors are shown by the modal, which stays open so the user can try again.
  async function confirmCooked(servings: number) {
    const result = await cookRecipe(id, servings, lang, swapChoices)
    setCooking(false)
    setCooked({ result, lang })
    // Load again: the ingredient statuses now reflect the smaller pantry.
    setAttempt((current) => current + 1)
  }

  const backLink = (
    <Link className="recipes-link" to="/recipes">
      {t('recipe.backToList')}
    </Link>
  )

  if (error) {
    return (
      <>
        {backLink}
        <p className="form-error" role="alert">
          {t(`recipe.${error}`)}
        </p>
        {error === 'loadFailed' && (
          <div>
            <button
              className="btn btn-secondary"
              type="button"
              onClick={() => {
                setError(null)
                setRecipe(null)
                setAttempt((current) => current + 1)
              }}
            >
              {t('recipes.retry')}
            </button>
          </div>
        )}
      </>
    )
  }

  if (!recipe) return <p role="status">{t('common.loading')}</p>

  const { rating } = recipe
  // The server uses substitutes for shopping and cooking, so wait until they can be shown.
  const swapsReady = !needsSwaps || swapResult !== null
  // The swap picked for an ingredient (else its first one), to show in the ingredient list.
  const swapFor = (item: RecipeIngredient): SwapOption | undefined => {
    const found = swapResult?.swaps.ingredients.find((f) => f.ingredient.id === item.ingredient.id)
    return found && chosenOption(found, swapChoices)
  }
  return (
    <>
      <header className="recipes-header">
        <h1 className="recipes-title">{recipe.title}</h1>
        {backLink}
      </header>

      <p>
        {t('recipe.minutes', { minutes: recipe.total_minutes })} ·{' '}
        {t('recipe.servings', { servings: recipe.servings })}
      </p>
      <p className="recipe-card-tags">{recipe.tags.map(tagLabel).join(' · ')}</p>

      {recipe.broken_restrictions.length > 0 && (
        <p className="recipe-notice recipe-notice-bad">
          {t('recipe.doesntFit', {
            names: recipe.broken_restrictions.map((r) => t(`restrictions.${r}`)).join(', '),
          })}
        </p>
      )}

      {needsSwaps && (
        <SwapSuggestions
          swaps={swapResult?.swaps ?? null}
          choices={swapChoices}
          onChoose={(original, substitute) =>
            setSwapChoices((current) => ({ ...current, [original]: substitute }))
          }
          checking={swapResult !== null && swapResult.key !== swapKey && !swapsFailed}
          failed={swapsFailed}
          onRetry={() => {
            setSwapsFailed(false)
            setSwapsAttempt((current) => current + 1)
          }}
        />
      )}

      <section className="recipe-section" aria-labelledby="recipe-ingredients">
        <h2 id="recipe-ingredients">{t('recipe.ingredients')}</h2>
        {recipe.leave_out.length > 0 && (
          <p className="recipe-notice">
            {t('recipe.leftOut', { names: recipe.leave_out.join(', ') })}. {t('recipe.leftOutHint')}
          </p>
        )}
        <ul className="recipe-ingredients">
          {recipe.ingredients.map((item) => (
            <IngredientRow key={item.ingredient.id} item={item} lang={lang} swap={swapFor(item)} />
          ))}
        </ul>
        <p className="field-hint">{t('recipe.checkLabels')}</p>
        <div className="recipe-actions">
          <button
            className="recipe-shop-btn"
            type="button"
            disabled={!swapsReady}
            onClick={() => {
              setAddedToList(false)
              setShopping(true)
            }}
          >
            <svg className="recipe-shop-icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M3 4h2l2.4 10.2a1 1 0 0 0 1 .8h8.9a1 1 0 0 0 1-.8L20 7H6" />
              <circle cx="9" cy="19" r="1.5" />
              <circle cx="17" cy="19" r="1.5" />
            </svg>
            {t('missing.button')}
          </button>
        </div>
        <div className="recipe-cook">
          <button
            className="recipe-cook-btn"
            type="button"
            disabled={!swapsReady}
            onClick={() => {
              setCooked(null)
              setCooking(true)
            }}
          >
            <svg className="recipe-cook-icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M5 12.5 10 17.5 19 7" />
            </svg>
            {t('cook.button')}
          </button>
        </div>
        {addedToList && (
          <p className="recipe-notice recipe-notice-good" role="status">
            {t('missing.added')}{' '}
            <Link className="recipes-link" to="/shopping-list">
              {t('missing.viewList')}
            </Link>
          </p>
        )}
        {/* Hidden after a language change: its names are in the old language. */}
        {cooked && cooked.lang === lang && (
          <div className="recipe-notice recipe-notice-good" role="status">
            <p>{t('cook.done')}</p>
            {cooked.result.not_taken.length > 0 && (
              // Not "missing": they cooked it, so they had these. The pantry just didn't list them.
              <p className="recipe-cook-not-listed">
                {t('cook.notInPantry', {
                  names: [...new Set(cooked.result.not_taken.map((n) => n.ingredient.name))].join(', '),
                })}
              </p>
            )}
          </div>
        )}
      </section>

      {shopping && (
        <MissingIngredientsModal
          recipe={recipe}
          swaps={swapChoices}
          onAdded={() => {
            setShopping(false)
            setAddedToList(true)
          }}
          onClose={() => setShopping(false)}
        />
      )}
      {cooking && (
        <CookRecipeModal
          recipe={recipe}
          swapFor={swapFor}
          onConfirm={confirmCooked}
          onClose={() => setCooking(false)}
        />
      )}

      <section className="recipe-section" aria-labelledby="recipe-steps">
        <h2 id="recipe-steps">{t('recipe.steps')}</h2>
        <ol className="recipe-steps">
          {recipe.steps.map((step, index) => (
            <li key={index}>{step}</li>
          ))}
        </ol>
      </section>

      <section className="recipe-section" aria-labelledby="recipe-rating">
        <h2 id="recipe-rating">{t('recipe.yourRating')}</h2>
        <div className="recipe-stars" role="group" aria-labelledby="recipe-rating">
          {STARS.map((star) => (
            <button
              key={star}
              className="recipe-star"
              type="button"
              disabled={saving}
              aria-label={t('recipe.rate', { stars: star })}
              aria-pressed={rating.mine === star}
              onClick={() => void saveRating(star)}
            >
              {rating.mine !== null && star <= rating.mine ? '★' : '☆'}
            </button>
          ))}
          {rating.mine !== null && (
            <button
              className="btn btn-secondary"
              type="button"
              disabled={saving}
              onClick={() => void saveRating(null)}
            >
              {t('recipe.removeRating')}
            </button>
          )}
        </div>
        <p>
          {rating.average === null
            ? t('recipe.noRatings')
            : t('recipe.average', { average: rating.average.toFixed(1), ratings: rating.count })}
        </p>
        {ratingFailed && (
          <p className="form-error" role="alert">
            {t('recipe.rateFailed')}
          </p>
        )}
      </section>
    </>
  )
}

function IngredientRow({ item, lang, swap }: { item: RecipeIngredient; lang: string; swap?: SwapOption }) {
  const { t } = useTranslation()
  const used = swap ?? item // the pantry status is for what will really be used
  // "400.000" -> "400". Digits stay 0-9 in every language, like the rest of the app.
  const amount = (quantity: string, unit: RecipeIngredient['unit']) => {
    const number = Number(quantity)
    // Never round a small amount down to "0".
    const text = number >= 0.01 ? String(Math.round(number * 100) / 100) : String(number)
    return unit ? `${text} ${t(`units.${unit}`)}` : text
  }

  return (
    <li className="recipe-ingredient">
      <div>
        <span className="recipe-ingredient-name">{item.ingredient.name}</span>{' '}
        <span>{item.quantity === null ? t('recipe.toTaste') : amount(item.quantity, item.unit)}</span>
        {item.note && <span> ({item.note})</span>}
        {item.optional && <span> · {t('recipe.optional')}</span>}
        {swap && (
          <p className="recipe-swap-line">
            {t('swaps.useInstead', {
              name: swap.ingredient.name,
              amount: formatAmount(swap.quantity, swap.unit && t(`units.${swap.unit}`), t('recipe.toTaste')),
            })}
          </p>
        )}
        {used.expires_on && (
          <p className="field-hint">
            {t(used.expires_on_estimated ? 'recipe.expiresAround' : 'recipe.expiresOn', {
              date: formatDay(used.expires_on, lang),
            })}
          </p>
        )}
      </div>
      <span className={`recipe-status recipe-status-${used.status}`}>
        {used.status === 'not_enough' && used.missing_quantity !== null
          ? t('recipe.needMore', { amount: amount(used.missing_quantity, used.unit) })
          : t(`recipe.status.${used.status}`)}
      </span>
    </li>
  )
}

export default RecipeDetail
