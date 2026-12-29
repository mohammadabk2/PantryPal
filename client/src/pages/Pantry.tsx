// TODO: when adding the barcode scanner here, lazy-load it so its libraries
// (html5-qrcode, @zxing) aren't downloaded with the pantry page:
//   const BarcodeScanner = lazy(() => import('../components/Scanner'))
// Declare it outside the component, show it only after the user clicks "Scan",
// and wrap it in <Suspense>. Any static import of Scanner.tsx (BarcodeDemo.tsx
// has one) can pull the libraries back into the main bundle, so lazy-load or
// remove those too.
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'
import { pickLanguage, searchIngredients, type Ingredient } from '../api/ingredients'
import {
  addPantryItem,
  deletePantryItem,
  getPantryItems,
  prolongPantryItem,
  updatePantryItem,
  UNITS,
  type PantryItem,
  type Unit,
} from '../api/pantryItems'
import ReviewActions from '../components/ReviewActions'
import { formatDay } from '../utils/formatDate'

type PantryErrorKey =
  | 'pantry.errors.loadFailed'
  | 'pantry.errors.saveFailed'
  | 'pantry.errors.deleteFailed'

interface ItemForm {
  name: string
  quantity: string
  unit: Unit | ''
  expirationDate: string
  barcode: string
  // The standard ingredient the item is matched to (needed for recipe suggestions).
  ingredient: { id: string; name: string } | null
}

const EMPTY_FORM: ItemForm = {
  name: '',
  quantity: '',
  unit: '',
  expirationDate: '',
  barcode: '',
  ingredient: null,
}

// Wait this long after the user stops typing before searching ingredients.
const SEARCH_DELAY_MS = 250

function Pantry() {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? 'en'
  const [items, setItems] = useState<PantryItem[]>([])
  const [form, setForm] = useState<ItemForm>(EMPTY_FORM)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [keepingId, setKeepingId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<PantryErrorKey | null>(null)
  const [suggestions, setSuggestions] = useState<Ingredient[]>([])

  // Suggest ingredients matching the typed name, until the item is matched to one.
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

  useEffect(() => {
    let cancelled = false
    getPantryItems()
      .then((loadedItems) => {
        if (!cancelled) setItems(loadedItems)
      })
      .catch(() => {
        if (!cancelled) setError('pantry.errors.loadFailed')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [])

  function resetForm() {
    setForm(EMPTY_FORM)
    setEditingId(null)
    setError(null)
  }

  function editItem(item: PantryItem) {
    setForm({
      name: item.name,
      quantity: item.quantity,
      unit: item.unit,
      expirationDate: item.expiration_date ?? '',
      barcode: item.barcode ?? '',
      ingredient: item.ingredient
        ? { id: item.ingredient.id, name: pickLanguage(item.ingredient.name, lang) }
        : null,
    })
    setEditingId(item.id)
    setError(null)
  }

  async function submitForm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!form.unit) return // the <select> is required, so the browser already blocks this
    setSaving(true)
    setError(null)

    const body = {
      name: form.name.trim(),
      quantity: form.quantity.trim(),
      unit: form.unit,
      expiration_date: form.expirationDate || null,
      barcode: form.barcode.trim() || null,
      ingredient_id: form.ingredient?.id ?? null,
    }

    try {
      const saved = editingId
        ? await updatePantryItem(editingId, body)
        : await addPantryItem(body)
      setItems((current) => [saved, ...current.filter((item) => item.id !== saved.id)])
      resetForm()
    } catch {
      setError('pantry.errors.saveFailed')
    } finally {
      setSaving(false)
    }
  }

  function chooseIngredient(ingredient: Ingredient) {
    setForm({
      ...form,
      name: form.name.trim() ? form.name : ingredient.name,
      unit: form.unit || ingredient.default_unit,
      ingredient: { id: ingredient.id, name: ingredient.name },
    })
    setSuggestions([])
  }

  async function removeItem(id: string) {
    setDeletingId(id)
    setError(null)
    try {
      await deletePantryItem(id)
      setItems((current) => current.filter((item) => item.id !== id))
      if (editingId === id) resetForm()
    } catch {
      setError('pantry.errors.deleteFailed')
    } finally {
      setDeletingId(null)
    }
  }

  async function keepItem(id: string, days: number) {
    setKeepingId(id)
    setError(null)
    try {
      const kept = await prolongPantryItem(id, days)
      setItems((current) => current.map((item) => (item.id === id ? kept : item)))
    } catch {
      setError('pantry.errors.saveFailed')
    } finally {
      setKeepingId(null)
    }
  }

  function dateLine(item: PantryItem) {
    if (item.expiration_date || !item.clear_by || !item.spoils_on) {
      return `${t('pantry.expirationDateLabel')}: ${item.expiration_date ?? t('pantry.noExpiry')}`
    }
    return t(item.clear_by < item.spoils_on ? 'pantry.finishedAround' : 'pantry.goodUntilAround', {
      date: formatDay(item.clear_by, lang),
    })
  }

  // Items to check come first; otherwise the order stays the same.
  const toReview = items.filter((item) => item.review)
  const shownItems = [...toReview, ...items.filter((item) => !item.review)]

  return (
    <>
      <LanguageSwitcher />
      <main className="pantry-page">
        <header className="pantry-header">
          <h1 className="pantry-title">{t('pantry.title')}</h1>
          <nav className="pantry-nav">
            <Link className="pantry-back-link" to="/shopping-list">
              {t('home.shoppingList')}
            </Link>
            <Link className="pantry-back-link" to="/">
              {t('pantry.backHome')}
            </Link>
          </nav>
        </header>

        <p>
          <Link className="btn btn-secondary" to="/pantry/scan-receipt">
            {t('pantry.scanReceipt')}
          </Link>
        </p>

        <section className="pantry-panel" aria-labelledby="pantry-form-title">
          <h2 id="pantry-form-title">
            {t(editingId ? 'pantry.editTitle' : 'pantry.addTitle')}
          </h2>
          <form className="form pantry-form" onSubmit={(event) => void submitForm(event)}>
            <label className="field">
              {t('pantry.nameLabel')}
              <input
                className="input"
                required
                maxLength={200}
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
              />
            </label>

            {form.ingredient ? (
              <div className="pantry-ingredient-link">
                <span>{t('pantry.matchedTo', { name: form.ingredient.name })}</span>
                <button
                  className="btn btn-secondary"
                  type="button"
                  onClick={() => setForm({ ...form, ingredient: null })}
                >
                  {t('pantry.unmatch')}
                </button>
              </div>
            ) : (
              suggestions.length > 0 && (
                <div className="pantry-suggestions">
                  <p className="field-hint" id="pantry-suggestions-hint">
                    {t('pantry.matchHint')}
                  </p>
                  <ul className="chips" aria-describedby="pantry-suggestions-hint">
                    {suggestions.map((ingredient) => (
                      <li key={ingredient.id}>
                        <button
                          className="chip"
                          type="button"
                          onClick={() => chooseIngredient(ingredient)}
                        >
                          {ingredient.name}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )
            )}

            <div className="pantry-form-grid">
              <label className="field">
                {t('pantry.quantityLabel')}
                <input
                  className="input"
                  type="number"
                  min="0.001"
                  max="9999999.999"
                  step="0.001"
                  required
                  value={form.quantity}
                  onChange={(event) => setForm({ ...form, quantity: event.target.value })}
                />
              </label>

              <label className="field">
                {t('pantry.unitLabel')}
                <select
                  className="input"
                  required
                  value={form.unit}
                  onChange={(event) => setForm({ ...form, unit: event.target.value as Unit | '' })}
                >
                  <option value="" disabled>
                    {t('pantry.unitPlaceholder')}
                  </option>
                  {UNITS.map((unit) => (
                    <option key={unit} value={unit}>
                      {t(`units.${unit}`)}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                {t('pantry.expirationDateLabel')}
                <input
                  className="input"
                  type="date"
                  value={form.expirationDate}
                  onChange={(event) => setForm({ ...form, expirationDate: event.target.value })}
                />
              </label>

              <label className="field">
                {t('pantry.barcodeLabel')}
                <input
                  className="input"
                  maxLength={64}
                  value={form.barcode}
                  onChange={(event) => setForm({ ...form, barcode: event.target.value })}
                />
              </label>
            </div>

            {error && (
              <p className="form-error" role="alert">
                {t(error)}
              </p>
            )}

            <div className="pantry-form-actions">
              <button className="btn" type="submit" disabled={saving}>
                {saving
                  ? t('pantry.saving')
                  : t(editingId ? 'pantry.save' : 'pantry.add')}
              </button>
              {editingId && (
                <button className="btn btn-secondary" type="button" onClick={resetForm}>
                  {t('pantry.cancel')}
                </button>
              )}
            </div>
          </form>
        </section>

        <section aria-labelledby="pantry-items-title">
          <h2 id="pantry-items-title">{t('pantry.itemsTitle')}</h2>
          {loading ? (
            <p>{t('pantry.loading')}</p>
          ) : error === 'pantry.errors.loadFailed' ? (
            <p className="form-error" role="alert">{t(error)}</p>
          ) : items.length === 0 ? (
            <p>{t('pantry.empty')}</p>
          ) : (
            <>
              {toReview.length > 0 && <p>{t('pantry.review.intro')}</p>}
              <ul className="pantry-items">
                {shownItems.map((item) => (
                  <li
                    className={item.review ? 'pantry-item pantry-item-review' : 'pantry-item'}
                    key={item.id}
                  >
                    <div className="pantry-item-details">
                      <h3>
                        {item.name}
                        {item.review && (
                          <span className={`pantry-tag pantry-tag-${item.review}`}>
                            {t(`pantry.review.${item.review}`)}
                          </span>
                        )}
                      </h3>
                      <p>
                        {item.quantity} {t(`units.${item.unit}`)}
                      </p>
                      <p>{dateLine(item)}</p>
                      {item.barcode && <p>{t('pantry.barcodeLabel')}: {item.barcode}</p>}
                      {item.ingredient && (
                        <p>{t('pantry.matchedTo', { name: pickLanguage(item.ingredient.name, lang) })}</p>
                      )}
                    </div>
                    <div className="pantry-item-actions">
                      {item.review && (
                        <ReviewActions
                          name={item.name}
                          busy={deletingId === item.id || keepingId === item.id}
                          onRemove={() => void removeItem(item.id)}
                          onKeep={(days) => void keepItem(item.id, days)}
                        />
                      )}
                      <button
                        className="btn btn-secondary"
                        type="button"
                        onClick={() => editItem(item)}
                      >
                        {t('pantry.edit')}
                      </button>
                      {!item.review && (
                        <button
                          className="btn btn-secondary"
                          type="button"
                          disabled={deletingId === item.id}
                          onClick={() => void removeItem(item.id)}
                        >
                          {deletingId === item.id ? t('pantry.deleting') : t('pantry.delete')}
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      </main>
    </>
  )
}

export default Pantry
