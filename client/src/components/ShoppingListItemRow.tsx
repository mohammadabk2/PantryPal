import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { pickLanguage } from '../api/ingredients'
import { UNITS, type Unit } from '../api/pantryItems'
import type { ShoppingListItem, ShoppingListItemPatch } from '../api/shoppingList'
import { formatQuantity } from '../utils/formatQuantity'

interface ShoppingListItemRowProps {
  item: ShoppingListItem
  /** A request for this item is running: its controls are disabled. */
  busy: boolean
  onTogglePurchased: (item: ShoppingListItem) => void
  /** Reject to keep the edit form open. */
  onSave: (id: string, changes: ShoppingListItemPatch) => Promise<void>
  onDelete: (id: string) => void
}

/** One line of the shopping list: tick it off, edit it in place, or delete it. */
function ShoppingListItemRow({ item, busy, onTogglePurchased, onSave, onDelete }: ShoppingListItemRowProps) {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? 'en'
  const [editing, setEditing] = useState(false)

  // A linked item shows its ingredient's name in the language the app shows now.
  const name = item.ingredient ? pickLanguage(item.ingredient.name, lang) : item.name
  const amount =
    item.quantity !== null && item.unit !== null
      ? `${formatQuantity(item.quantity)} ${t(`units.${item.unit}`)}`
      : null
  const checkboxId = `shopping-item-${item.id}`

  if (editing) {
    return (
      <li className="shopping-item shopping-item-editing">
        <EditForm
          item={item}
          displayName={name}
          busy={busy}
          onCancel={() => setEditing(false)}
          onSave={async (changes) => {
            await onSave(item.id, changes)
            setEditing(false)
          }}
        />
      </li>
    )
  }

  return (
    <li className={`shopping-item${item.purchased ? ' shopping-item-purchased' : ''}`}>
      <input
        id={checkboxId}
        className="shopping-checkbox"
        type="checkbox"
        checked={item.purchased}
        disabled={busy}
        onChange={() => onTogglePurchased(item)}
      />
      <label className="shopping-item-text" htmlFor={checkboxId}>
        <span className="shopping-item-name">{name}</span>
        {amount && <span className="shopping-item-amount">{amount}</span>}
      </label>
      <div className="shopping-item-actions">
        {!item.purchased && (
          <button
            className="shopping-icon-btn"
            type="button"
            disabled={busy}
            aria-label={t('shopping.editItem', { name })}
            title={t('shopping.edit')}
            onClick={() => setEditing(true)}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M4 20h4L19 9l-4-4L4 16v4Z" />
              <path d="m13.5 6.5 4 4" />
            </svg>
          </button>
        )}
        <button
          className="shopping-icon-btn shopping-icon-btn-danger"
          type="button"
          disabled={busy}
          aria-label={t('shopping.deleteItem', { name })}
          title={t('shopping.delete')}
          onClick={() => onDelete(item.id)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 7h16" />
            <path d="M9 7V4h6v3" />
            <path d="M6 7l1 13h10l1-13" />
          </svg>
        </button>
      </div>
    </li>
  )
}

function EditForm({
  item,
  displayName,
  busy,
  onCancel,
  onSave,
}: {
  item: ShoppingListItem
  displayName: string
  busy: boolean
  onCancel: () => void
  onSave: (changes: ShoppingListItemPatch) => Promise<void>
}) {
  const { t } = useTranslation()
  const [name, setName] = useState(item.name)
  const [quantity, setQuantity] = useState(item.quantity === null ? '' : formatQuantity(item.quantity))
  const [unit, setUnit] = useState<Unit | ''>(item.unit ?? '')
  const [error, setError] = useState<'amountAndUnit' | 'saveFailed' | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = quantity.trim()
    if (Boolean(trimmed) !== Boolean(unit)) {
      setError('amountAndUnit')
      return
    }
    setError(null)
    try {
      const amount = { quantity: trimmed || null, unit: unit || null }
      // A linked item is shown by its ingredient's name, so its own name isn't edited.
      await onSave(item.ingredient ? amount : { name: name.trim(), ...amount })
    } catch {
      setError('saveFailed')
    }
  }

  return (
    <form className="shopping-edit-form" onSubmit={(event) => void submit(event)}>
      {item.ingredient ? (
        <p className="shopping-field-name shopping-edit-title">{displayName}</p>
      ) : (
        <label className="field shopping-field-name">
          {t('shopping.nameLabel')}
          <input
            className="input"
            required
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
      )}
      <label className="field">
        {t('shopping.quantityLabel')}
        <input
          className="input"
          type="number"
          inputMode="decimal"
          min="0.001"
          max="9999999.999"
          step="0.001"
          value={quantity}
          onChange={(event) => setQuantity(event.target.value)}
        />
      </label>
      <label className="field">
        {t('shopping.unitLabel')}
        <select className="input" value={unit} onChange={(event) => setUnit(event.target.value as Unit | '')}>
          <option value="">{t('shopping.noUnit')}</option>
          {UNITS.map((u) => (
            <option key={u} value={u}>
              {t(`units.${u}`)}
            </option>
          ))}
        </select>
      </label>
      {error && (
        <p className="form-error shopping-form-error" role="alert">
          {t(`shopping.errors.${error}`)}
        </p>
      )}
      <div className="shopping-edit-actions">
        <button className="btn btn-secondary" type="button" disabled={busy} onClick={onCancel}>
          {t('shopping.cancel')}
        </button>
        <button className="btn" type="submit" disabled={busy}>
          {busy ? t('shopping.saving') : t('shopping.save')}
        </button>
      </div>
    </form>
  )
}

export default ShoppingListItemRow
