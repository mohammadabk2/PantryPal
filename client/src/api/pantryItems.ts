import { apiFetch } from './client'

/** Units the backend accepts (Unit in backend/app/recipes/units.py). Labels: units.<unit>. */
export const UNITS = ['g', 'kg', 'ml', 'l', 'tsp', 'tbsp', 'cup', 'pcs'] as const
export type Unit = (typeof UNITS)[number]

/** The standard ingredient a pantry item is linked to. `name` has every language. */
export interface LinkedIngredient {
  id: string
  slug: string
  name: Record<string, string>
}

export type Review = 'expired' | 'finished'

export interface PantryItem {
  id: string
  user_id: string
  name: string
  quantity: string
  unit: Unit
  expiration_date: string | null
  barcode: string | null
  ingredient_id: string | null
  ingredient: LinkedIngredient | null
  /** Estimates for fresh food with no expiration_date: last day it's probably good, and the day
   * it's probably gone (spoiled or used up). Null for everything else. */
  spoils_on: string | null
  clear_by: string | null
  /** Set once clear_by has passed: ask the user whether it's really gone. */
  review: Review | null
}

export interface PantryItemInput {
  name: string
  quantity: string
  unit: Unit
  expiration_date: string | null
  barcode: string | null
  ingredient_id: string | null
}

export type PantryItemPatch = Partial<PantryItemInput>

export function getPantryItems() {
  return apiFetch<PantryItem[]>('/me/pantry-items')
}

export function addPantryItem(item: PantryItemInput) {
  return apiFetch<PantryItem>('/me/pantry-items', { method: 'POST', body: item })
}

export function updatePantryItem(id: string, changes: PantryItemPatch) {
  return apiFetch<PantryItem>(`/me/pantry-items/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: changes,
  })
}

/** Keep an item with an estimated date for `days` more days. */
export function prolongPantryItem(id: string, days: number) {
  return apiFetch<PantryItem>(`/me/pantry-items/${encodeURIComponent(id)}/prolong`, {
    method: 'POST',
    body: { days },
  })
}

export function deletePantryItem(id: string) {
  return apiFetch<void>(`/me/pantry-items/${encodeURIComponent(id)}`, { method: 'DELETE' })
}
