import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'
import ShoppingListItemRow from '../components/ShoppingListItemRow'
import { searchIngredients, type Ingredient } from '../api/ingredients'
import { UNITS, type Unit } from '../api/pantryItems'
import {
  addShoppingListItem,
  clearPurchased,
  deleteShoppingListItem,
  getShoppingList,
  purchaseItems,
  updateShoppingListItem,
  type ShoppingListItem,
  type ShoppingListItemPatch,
} from '../api/shoppingList'
import '../styles/shoppingList.css'

type ErrorKey = 'loadFailed' | 'saveFailed' | 'deleteFailed' | 'purchaseFailed' | 'clearFailed' | 'amountAndUnit'

interface AddForm {
  name: string
  quantity: string
  unit: Unit | ''
  ingredient: { id: string; name: string } | null
}

const EMPTY_FORM: AddForm = { name: '', quantity: '', unit: '', ingredient: null }
const SEARCH_DELAY_MS = 250 // like the pantry page

/** Same order as the server: to buy first, then bought; by when they were added, then by name. */
function sortItems(items: ShoppingListItem[]) {
  return [...items].sort(
    (a, b) =>
      Number(a.purchased) - Number(b.purchased) ||
      a.created_at.localeCompare(b.created_at) ||
      a.name.localeCompare(b.name),
  )
}

/** Puts the saved items in place of their old versions (or adds them), keeping the order. */
function upsert(items: ShoppingListItem[], saved: ShoppingListItem[]) {
  const ids = new Set(saved.map((item) => item.id))
  return sortItems([...items.filter((item) => !ids.has(item.id)), ...saved])
}

/** /shopping-list */
function ShoppingList() {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? 'en'
  const [items, setItems] = useState<ShoppingListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [attempt, setAttempt] = useState(0) // bump to load again
  const [error, setError] = useState<ErrorKey | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set())
  const [form, setForm] = useState<AddForm>(EMPTY_FORM)
  const [adding, setAdding] = useState(false)
  const [clearing, setClearing] = useState(false)
  const [suggestions, setSuggestions] = useState<Ingredient[]>([])

  useEffect(() => {
    let cancelled = false
    getShoppingList()
      .then((loaded) => {
        if (cancelled) return
        setItems(loaded)
        setError(null)
      })
      .catch(() => {
        if (!cancelled) setError('loadFailed')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [attempt])

  // Suggest ingredients for the typed name, until one is picked.
  const searchText = form.ingredient ? '' : form.name.trim()
  useEffect(() => {
    let cancelled = false
    const timer = setTimeout(() => {
      if (!searchText) {
        setSuggestions([])
        return
      }
      searchIngredients(searchText, lang)
        .then((found) => {
          if (!cancelled) setSuggestions(found)
        })
        .catch(() => {
          if (!cancelled) setSuggestions([]) // suggestions are optional; stay quiet
        })
    }, SEARCH_DELAY_MS)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [searchText, lang])

  /** Runs a request for one item, with that item's controls disabled meanwhile. */
  async function withBusy(id: string, run: () => Promise<void>) {
    setBusyIds((current) => new Set(current).add(id))
    try {
      await run()
    } finally {
      setBusyIds((current) => {
        const next = new Set(current)
        next.delete(id)
        return next
      })
    }
  }

  function showError(key: ErrorKey) {
    setNotice(null)
    setError(key)
  }

  async function submitAdd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const quantity = form.quantity.trim()
    if (Boolean(quantity) !== Boolean(form.unit)) {
      showError('amountAndUnit')
      return
    }
    setAdding(true)
    setError(null)
    setNotice(null)
    try {
      const saved = await addShoppingListItem({
        name: form.name.trim(),
        quantity: quantity || null,
        unit: form.unit || null,
        ingredient_id: form.ingredient?.id ?? null,
      })
      setItems((current) => upsert(current, [saved]))
      setForm(EMPTY_FORM)
    } catch {
      showError('saveFailed')
    } finally {
      setAdding(false)
    }
  }

  function chooseIngredient(ingredient: Ingredient) {
    setForm({
      ...form,
      name: form.name.trim() ? form.name : ingredient.name,
      ingredient: { id: ingredient.id, name: ingredient.name },
    })
    setSuggestions([])
  }

  function togglePurchased(item: ShoppingListItem) {
    setError(null)
    setNotice(null)
    void withBusy(item.id, async () => {
      try {
        if (item.purchased) {
          // Untick only: whatever went into the pantry stays there.
          const saved = await updateShoppingListItem(item.id, { purchased: false })
          setItems((current) => upsert(current, [saved]))
        } else {
          const result = await purchaseItems([item.id])
          setItems((current) => upsert(current, result.items))
          setNotice(result.pantry_items.length > 0 ? t('shopping.addedToPantry') : t('shopping.boughtNoAmount'))
        }
      } catch {
        showError('purchaseFailed')
      }
    })
  }

  async function saveItem(id: string, changes: ShoppingListItemPatch) {
    setError(null)
    setNotice(null)
    await withBusy(id, async () => {
      const saved = await updateShoppingListItem(id, changes) // a failure is shown by the edit form
      setItems((current) => upsert(current, [saved]))
    })
  }

  function deleteItem(id: string) {
    setError(null)
    setNotice(null)
    void withBusy(id, async () => {
      try {
        await deleteShoppingListItem(id)
        setItems((current) => current.filter((item) => item.id !== id))
      } catch {
        showError('deleteFailed')
      }
    })
  }

  async function clearBought() {
    setClearing(true)
    setError(null)
    setNotice(null)
    try {
      await clearPurchased()
      setItems((current) => current.filter((item) => !item.purchased))
    } catch {
      showError('clearFailed')
    } finally {
      setClearing(false)
    }
  }

  const toBuy = items.filter((item) => !item.purchased)
  const bought = items.filter((item) => item.purchased)
  const rowProps = (item: ShoppingListItem) => ({
    item,
    busy: busyIds.has(item.id),
    onTogglePurchased: togglePurchased,
    onSave: saveItem,
    onDelete: deleteItem,
  })

  return (
    <>
      <LanguageSwitcher />
      <main className="shopping-page">
        <header className="shopping-header">
          <h1 className="shopping-title">{t('shopping.title')}</h1>
          <nav className="shopping-nav">
            <Link to="/pantry">{t('home.pantry')}</Link>
            <Link to="/recipes">{t('home.recipes')}</Link>
            <Link to="/">{t('shopping.backHome')}</Link>
          </nav>
        </header>

        <section className="shopping-panel" aria-labelledby="shopping-add-title">
          <h2 id="shopping-add-title">{t('shopping.addTitle')}</h2>
          <form className="shopping-add-form" onSubmit={(event) => void submitAdd(event)}>
            <label className="field shopping-field-name">
              {t('shopping.nameLabel')}
              <input
                className="input"
                required
                maxLength={200}
                placeholder={t('shopping.namePlaceholder')}
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value, ingredient: null })}
              />
            </label>
            <label className="field">
              {t('shopping.quantityLabel')}
              <input
                className="input"
                type="number"
                inputMode="decimal"
                min="0.001"
                max="9999999.999"
                step="0.001"
                value={form.quantity}
                onChange={(event) => setForm({ ...form, quantity: event.target.value })}
              />
            </label>
            <label className="field">
              {t('shopping.unitLabel')}
              <select
                className="input"
                value={form.unit}
                onChange={(event) => setForm({ ...form, unit: event.target.value as Unit | '' })}
              >
                <option value="">{t('shopping.noUnit')}</option>
                {UNITS.map((unit) => (
                  <option key={unit} value={unit}>
                    {t(`units.${unit}`)}
                  </option>
                ))}
              </select>
            </label>
            <button className="btn shopping-add-btn" type="submit" disabled={adding}>
              {adding ? t('shopping.adding') : t('shopping.add')}
            </button>

            {form.ingredient ? (
              <p className="field-hint shopping-match">
                {t('shopping.matchedTo', { name: form.ingredient.name })}{' '}
                <button
                  className="shopping-link-btn"
                  type="button"
                  onClick={() => setForm({ ...form, ingredient: null })}
                >
                  {t('shopping.unmatch')}
                </button>
              </p>
            ) : (
              suggestions.length > 0 && (
                <div className="shopping-match">
                  <p className="field-hint" id="shopping-suggestions-hint">
                    {t('shopping.matchHint')}
                  </p>
                  <ul className="chips" aria-describedby="shopping-suggestions-hint">
                    {suggestions.map((ingredient) => (
                      <li key={ingredient.id}>
                        <button className="chip" type="button" onClick={() => chooseIngredient(ingredient)}>
                          {ingredient.name}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )
            )}
          </form>
        </section>

        <div aria-live="polite">
          {notice && <p className="shopping-notice">{notice}</p>}
          {error && error !== 'loadFailed' && (
            <p className="form-error" role="alert">
              {t(`shopping.errors.${error}`)}
            </p>
          )}
        </div>

        {loading ? (
          <p role="status">{t('shopping.loading')}</p>
        ) : error === 'loadFailed' ? (
          <div className="shopping-failed">
            <p className="form-error" role="alert">
              {t('shopping.errors.loadFailed')}
            </p>
            <button
              className="btn btn-secondary"
              type="button"
              onClick={() => {
                setLoading(true)
                setError(null)
                setAttempt((current) => current + 1)
              }}
            >
              {t('shopping.retry')}
            </button>
          </div>
        ) : items.length === 0 ? (
          <div className="shopping-empty">
            <p>{t('shopping.empty')}</p>
            <p className="field-hint">{t('shopping.emptyHint')}</p>
            <Link className="btn btn-secondary" to="/recipes">
              {t('shopping.browseRecipes')}
            </Link>
          </div>
        ) : (
          <>
            <section className="shopping-section" aria-labelledby="shopping-to-buy">
              <h2 id="shopping-to-buy">
                {t('shopping.toBuy')} <span className="shopping-count">{toBuy.length}</span>
              </h2>
              {toBuy.length === 0 ? (
                <p className="field-hint">{t('shopping.allBought')}</p>
              ) : (
                <ul className="shopping-items">
                  {toBuy.map((item) => (
                    <ShoppingListItemRow key={item.id} {...rowProps(item)} />
                  ))}
                </ul>
              )}
            </section>

            {bought.length > 0 && (
              <section className="shopping-section" aria-labelledby="shopping-bought">
                <div className="shopping-section-header">
                  <h2 id="shopping-bought">
                    {t('shopping.bought')} <span className="shopping-count">{bought.length}</span>
                  </h2>
                  <button
                    className="btn btn-secondary"
                    type="button"
                    disabled={clearing}
                    onClick={() => void clearBought()}
                  >
                    {clearing ? t('shopping.clearing') : t('shopping.clearBought')}
                  </button>
                </div>
                <ul className="shopping-items">
                  {bought.map((item) => (
                    <ShoppingListItemRow key={item.id} {...rowProps(item)} />
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </main>
    </>
  )
}

export default ShoppingList
