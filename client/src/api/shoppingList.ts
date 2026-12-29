import { appendChoices, type SwapChoices } from './recipes'
import { apiFetch } from './client'
import type { Ingredient } from './ingredients'
import type { LinkedIngredient, PantryItem, Unit } from './pantryItems'

// These mirror backend/app/schemas/shopping_list_item.py

export interface ShoppingListItem {
  id: string
  name: string
  quantity: string | null // null: any amount ("bread"); unit is null too
  unit: Unit | null
  ingredient_id: string | null
  ingredient: LinkedIngredient | null
  purchased: boolean
  purchased_at: string | null
  created_at: string
}

export interface ShoppingListItemInput {
  name: string
  quantity: string | null // both or neither
  unit: Unit | null
  ingredient_id: string | null
}

export type ShoppingListItemPatch = Partial<ShoppingListItemInput> & { purchased?: boolean }

/** What the pantry lacks for a recipe. Nothing is saved. */
export interface MissingIngredient {
  ingredient: Ingredient
  quantity: string | null // to buy, in `unit`; null: any amount ("to taste")
  unit: Unit | null
}

export interface PurchaseResult {
  items: ShoppingListItem[] // now marked bought
  pantry_items: PantryItem[] // pantry items created or increased
}

const BASE = '/me/shopping-list-items'

/** Items still to buy first, then bought ones. */
export function getShoppingList() {
  return apiFetch<ShoppingListItem[]>(BASE)
}

/** Adds an item, or merges it into the same item already on the list. */
export function addShoppingListItem(item: ShoppingListItemInput) {
  return apiFetch<ShoppingListItem>(BASE, { method: 'POST', body: item })
}

/** Changes an item. `purchased` only ticks it on or off: use purchaseItems to also fill the pantry. */
export function updateShoppingListItem(id: string, changes: ShoppingListItemPatch) {
  return apiFetch<ShoppingListItem>(`${BASE}/${encodeURIComponent(id)}`, { method: 'PATCH', body: changes })
}

export function deleteShoppingListItem(id: string) {
  return apiFetch<void>(`${BASE}/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

/** Marks items bought and adds them to the pantry (items with no amount are only marked). */
export function purchaseItems(itemIds: string[], addToPantry = true) {
  return apiFetch<PurchaseResult>(`${BASE}/purchase`, {
    method: 'POST',
    body: { item_ids: itemIds, add_to_pantry: addToPantry },
  })
}

/** Removes every bought item. */
export function clearPurchased() {
  return apiFetch<void>(`${BASE}/purchased`, { method: 'DELETE' })
}

/** What the pantry lacks to cook `servings` servings, with the user's swaps. Names come back in `lang`. */
export function getMissingIngredients(recipeId: string, servings: number, lang: string, swaps: SwapChoices = {}) {
  const query = new URLSearchParams({ servings: String(servings), lang })
  appendChoices(query, swaps)
  return apiFetch<MissingIngredient[]>(`/me/recipes/${encodeURIComponent(recipeId)}/missing?${query}`)
}

/** Adds the chosen missing ingredients to the list. Returns the items added or increased. */
export function addMissingToList(
  recipeId: string,
  servings: number,
  ingredientIds: string[],
  lang: string,
  swaps: SwapChoices = {},
) {
  const query = new URLSearchParams({ lang })
  return apiFetch<ShoppingListItem[]>(`${BASE}/from-recipe/${encodeURIComponent(recipeId)}?${query}`, {
    method: 'POST',
    body: { servings, ingredient_ids: ingredientIds, swaps },
  })
}
