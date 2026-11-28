import { apiFetch } from './client'

/** Units the backend accepts (Unit in backend/app/recipes/units.py). Labels: units.<unit>. */
export const UNITS = ['g', 'kg', 'ml', 'l', 'tsp', 'tbsp', 'cup', 'pcs'] as const
export type Unit = (typeof UNITS)[number]

export interface PantryItem {
  id: string
  user_id: string
  name: string
  quantity: string
  unit: Unit
  expiration_date: string | null
  barcode: string | null
}

export interface PantryItemInput {
  name: string
  quantity: string
  unit: Unit
  expiration_date: string | null
  barcode: string | null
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

export function deletePantryItem(id: string) {
  return apiFetch<void>(`/me/pantry-items/${encodeURIComponent(id)}`, { method: 'DELETE' })
}
