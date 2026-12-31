import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'
import {
  getRecipes,
  getRecommendations,
  type RecipeScore,
  type RecipeSummary,
} from '../api/recipes'
import { useTagLabel } from '../i18n/useTagLabel'
import '../styles/recipes.css'

type Mode = 'all' | 'recommended'
type Listed = RecipeSummary & { score?: RecipeScore; estimated_cost?: number | null }

/** The score factors we have a user-facing reason for (the ones that raise a score). */
type Reason = 'expiring' | 'pantry' | 'likes' | 'rating'
const REASONS: Reason[] = ['expiring', 'pantry', 'likes', 'rating']

/** The single biggest reason a recipe was recommended, if any factor raised its score. */
function topReason(score: RecipeScore): Reason | null {
  let best: Reason | null = null
  let most = 0
  for (const feature of REASONS) {
    const value = score.contributions[feature] ?? 0
    if (value > most) {
      most = value
      best = feature
    }
  }
  return best
}

/** Recipes that fit the user's diet: either all of them, or ranked recommendations. */
function Recipes() {
  const { t, i18n } = useTranslation()
  const tagLabel = useTagLabel()
  const lang = i18n.resolvedLanguage ?? 'en'
  const [mode, setMode] = useState<Mode>('recommended')
  const [recipes, setRecipes] = useState<Listed[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0) // bump to retry loading
  const [selected, setSelected] = useState(new Set<string>())

  useEffect(() => {
    let cancelled = false
    const load = mode === 'recommended' ? getRecommendations(lang) : getRecipes(lang)
    load
      .then((loaded) => {
        if (cancelled) return
        setRecipes(loaded)
        setFailed(false)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [lang, mode, attempt])

  const tags = [...new Set(recipes?.flatMap((recipe) => recipe.tags))].sort((a, b) =>
    tagLabel(a).localeCompare(tagLabel(b), lang),
  )
  // Keep the loaded order (ranked in recommended mode); only drop what the tags filter out.
  const shown = (recipes ?? []).filter((recipe) =>
    [...selected].every((tag) => recipe.tags.includes(tag)),
  )

  function toggle(tag: string) {
    const next = new Set(selected)
    if (next.has(tag)) next.delete(tag)
    else next.add(tag)
    setSelected(next)
  }

  function changeMode(next: Mode) {
    if (next === mode) return
    setRecipes(null) // show the loading state while the other list loads
    setMode(next)
  }

  function retry() {
    setFailed(false)
    setAttempt((current) => current + 1)
  }

  return (
    <>
      <LanguageSwitcher />
      <main className="recipes-page">
        <header className="recipes-header">
          <h1 className="recipes-title">{t('recipes.title')}</h1>
          <nav className="recipes-nav">
            <Link className="recipes-link" to="/shopping-list">
              {t('home.shoppingList')}
            </Link>
            <Link className="recipes-link" to="/settings">
              {t('settings.title')}
            </Link>
            <Link className="recipes-link" to="/">
              {t('recipes.backHome')}
            </Link>
          </nav>
        </header>

        <div className="recipes-modes" role="tablist" aria-label={t('recipes.view')}>
          <button
            className="recipes-mode"
            type="button"
            role="tab"
            aria-selected={mode === 'recommended'}
            onClick={() => changeMode('recommended')}
          >
            {t('recipes.recommended')}
          </button>
          <button
            className="recipes-mode"
            type="button"
            role="tab"
            aria-selected={mode === 'all'}
            onClick={() => changeMode('all')}
          >
            {t('recipes.all')}
          </button>
        </div>

        {failed ? (
          <div className="recipes-failed">
            <p className="form-error" role="alert">
              {t('recipes.loadFailed')}
            </p>
            <button className="btn btn-secondary" type="button" onClick={retry}>
              {t('recipes.retry')}
            </button>
          </div>
        ) : recipes === null ? (
          <p role="status">{t('common.loading')}</p>
        ) : (
          <>
            <div className="chips" role="group" aria-label={t('recipes.filter')}>
              {tags.map((tag) => (
                <button
                  key={tag}
                  className="chip"
                  type="button"
                  aria-pressed={selected.has(tag)}
                  onClick={() => toggle(tag)}
                >
                  {tagLabel(tag)}
                </button>
              ))}
            </div>

            {shown.length === 0 ? (
              <p role="status">{t('recipes.empty')}</p>
            ) : (
              <ul className="recipe-cards">
                {shown.map((recipe) => {
                  const reason = recipe.score && topReason(recipe.score)
                  return (
                    <li key={recipe.id}>
                      <Link className="recipe-card" to={`/recipes/${recipe.id}`}>
                        {reason && (
                          <span className="recipe-card-reason">{t(`recipes.reason.${reason}`)}</span>
                        )}
                        <h2>{recipe.title}</h2>
                        <p>
                          {t('recipe.minutes', { minutes: recipe.total_minutes })} ·{' '}
                          {t('recipe.servings', { servings: recipe.servings })}
                        </p>
                        <p className="recipe-card-tags">{recipe.tags.map(tagLabel).join(' · ')}</p>
                        {recipe.estimated_cost === null && (
                          <p className="recipe-card-cost">{t('recipes.costUnavailable')}</p>
                        )}
                        {recipe.estimated_cost != null && recipe.estimated_cost > 0 && (
                          <p className="recipe-card-cost">
                            {t('recipes.estimatedCost', { cost: Math.round(recipe.estimated_cost) })}
                          </p>
                        )}
                        {recipe.leave_out.length > 0 && (
                          <p className="recipe-card-left-out">
                            {t('recipe.leftOut', { names: recipe.leave_out.join(', ') })}
                          </p>
                        )}
                      </Link>
                    </li>
                  )
                })}
              </ul>
            )}
          </>
        )}
      </main>
    </>
  )
}

export default Recipes
