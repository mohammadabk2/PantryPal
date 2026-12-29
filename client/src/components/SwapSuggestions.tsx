import { useTranslation } from 'react-i18next'
import type { Unit } from '../api/pantryItems'
import type { RecipeSwaps, Restriction } from '../api/recipes'
import { chosenOption, formatAmount, keepsOriginal } from '../utils/swaps'

interface SwapSuggestionsProps {
  /** null while the first load is running. */
  swaps: RecipeSwaps | null
  /** Original ingredient slug -> the substitute the user picked, or the original to keep it. The rest
   * use their first option. */
  choices: Record<string, string>
  onChoose: (original: string, substitute: string) => void
  /** A new check (after a choice) is running: the old result stays on screen meanwhile. */
  checking: boolean
  failed: boolean
  onRetry: () => void
}

/**
 * "Make it fit your diet": for each ingredient that breaks the user's diet, the substitutes that
 * fit it, to choose from. The recipe isn't changed; the page only shows what to use instead.
 */
function SwapSuggestions({ swaps, choices, onChoose, checking, failed, onRetry }: SwapSuggestionsProps) {
  const { t } = useTranslation()
  const restrictionNames = (list: Restriction[]) => list.map((r) => t(`restrictions.${r}`)).join(', ')
  const amount = (quantity: string | null, unit: Unit | null) =>
    formatAmount(quantity, unit && t(`units.${unit}`), t('recipe.toTaste'))

  let body
  if (failed) {
    body = (
      <div className="swaps-state">
        <p className="form-error" role="alert">
          {t('swaps.loadFailed')}
        </p>
        <button className="btn btn-secondary" type="button" onClick={onRetry}>
          {t('swaps.retry')}
        </button>
      </div>
    )
  } else if (swaps === null) {
    body = (
      <p className="swaps-state" role="status">
        {t('swaps.loading')}
      </p>
    )
  } else if (swaps.ingredients.length === 0) {
    // The recipe breaks the diet only in ways swaps can't fix (shouldn't happen with our data).
    body = <p className="swaps-state">{t('swaps.none')}</p>
  } else {
    body = (
      <>
        <ul className="swaps-list">
          {swaps.ingredients.map((found) => {
            const picked = chosenOption(found, choices)
            const groupName = `swap-${found.ingredient.slug}`
            return (
              <li key={found.ingredient.id} className="swaps-item">
                <fieldset className="swaps-fieldset" disabled={checking}>
                  <legend className="swaps-legend">
                    <span className="swaps-original">
                      {t('swaps.insteadOf', { name: found.ingredient.name })}{' '}
                      <span className="swaps-amount">{amount(found.quantity, found.unit)}</span>
                    </span>
                    <span className="swaps-breaks">{t('swaps.breaks', { names: restrictionNames(found.breaks) })}</span>
                  </legend>
                  {found.options.length === 0 ? (
                    <p className="field-hint">{t('swaps.noOption')}</p>
                  ) : (
                    <div className="swaps-options">
                      {found.options.map((option) => {
                        const id = `${groupName}-${option.ingredient.slug}`
                        return (
                          <label key={option.ingredient.id} className="swaps-option" htmlFor={id}>
                            <input
                              id={id}
                              type="radio"
                              name={groupName}
                              checked={picked?.ingredient.slug === option.ingredient.slug}
                              onChange={() => onChoose(found.ingredient.slug, option.ingredient.slug)}
                            />
                            <span className="swaps-option-text">
                              <span className="swaps-option-main">
                                <span className="swaps-option-name">{option.ingredient.name}</span>
                                <span className="swaps-amount">{amount(option.quantity, option.unit)}</span>
                              </span>
                              {option.note && <span className="swaps-note">{option.note}</span>}
                            </span>
                          </label>
                        )
                      })}
                      <label className="swaps-option" htmlFor={`${groupName}-keep`}>
                        <input
                          id={`${groupName}-keep`}
                          type="radio"
                          name={groupName}
                          checked={keepsOriginal(found, choices)}
                          onChange={() => onChoose(found.ingredient.slug, found.ingredient.slug)}
                        />
                        <span className="swaps-option-text">
                          <span className="swaps-option-main">
                            <span className="swaps-option-name">
                              {t('swaps.keep', { name: found.ingredient.name })}
                            </span>
                            <span className="swaps-amount">{amount(found.quantity, found.unit)}</span>
                          </span>
                        </span>
                      </label>
                    </div>
                  )}
                </fieldset>
              </li>
            )
          })}
        </ul>
        <p
          className={`swaps-result ${swaps.fits_with_swaps ? 'swaps-result-good' : 'swaps-result-bad'}`}
          role="status"
          aria-live="polite"
        >
          {checking
            ? t('swaps.checking')
            : swaps.fits_with_swaps
              ? t('swaps.fits')
              : t('swaps.stillBroken', { names: restrictionNames(swaps.still_broken) })}
        </p>
      </>
    )
  }

  return (
    <section className="recipe-section swaps" aria-labelledby="recipe-swaps">
      <h2 id="recipe-swaps">{t('swaps.title')}</h2>
      <p className="field-hint">{t('swaps.intro')}</p>
      {body}
    </section>
  )
}

export default SwapSuggestions
