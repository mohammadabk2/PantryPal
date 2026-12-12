import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'
import { getRecipes, type RecipeSummary } from '../api/recipes'
import { useTagLabel } from '../i18n/useTagLabel'
import '../styles/recipes.css'

/** All recipes that fit the user's diet, filtered by tag. */
function Recipes() {
  const { t, i18n } = useTranslation()
  const tagLabel = useTagLabel()
  const lang = i18n.resolvedLanguage ?? 'en'
  const [recipes, setRecipes] = useState<RecipeSummary[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0) // bump to retry loading
  const [selected, setSelected] = useState(new Set<string>())

  useEffect(() => {
    let cancelled = false
    getRecipes(lang)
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
  }, [lang, attempt])

  const tags = [...new Set(recipes?.flatMap((recipe) => recipe.tags))].sort((a, b) =>
    tagLabel(a).localeCompare(tagLabel(b), lang),
  )
  const shown = (recipes ?? []).filter((recipe) =>
    [...selected].every((tag) => recipe.tags.includes(tag)),
  )

  function toggle(tag: string) {
    const next = new Set(selected)
    if (next.has(tag)) next.delete(tag)
    else next.add(tag)
    setSelected(next)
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
                {shown.map((recipe) => (
                  <li key={recipe.id}>
                    <Link className="recipe-card" to={`/recipes/${recipe.id}`}>
                      <h2>{recipe.title}</h2>
                      <p>
                        {t('recipe.minutes', { minutes: recipe.total_minutes })} ·{' '}
                        {t('recipe.servings', { servings: recipe.servings })}
                      </p>
                      <p className="recipe-card-tags">{recipe.tags.map(tagLabel).join(' · ')}</p>
                      {recipe.leave_out.length > 0 && (
                        <p className="recipe-card-left-out">
                          {t('recipe.leftOut', { names: recipe.leave_out.join(', ') })}
                        </p>
                      )}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </main>
    </>
  )
}

export default Recipes
