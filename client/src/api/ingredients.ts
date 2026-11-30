import { apiFetch } from './client'
import type { Unit } from './pantryItems'

// Mirrors IngredientRead in backend/app/schemas/recipe.py
export interface Ingredient {
  id: string
  slug: string
  name: string // in the requested language
  default_unit: Unit
}

/** Ingredients whose name, in any language, contains `query`. Names come back in `lang`. */
export function searchIngredients(query: string, lang: string, limit = 6) {
  const params = new URLSearchParams({ q: query, lang, limit: String(limit) })
  return apiFetch<Ingredient[]>(`/ingredients?${params}`)
}

/** Text in `lang` from {"en": ..., "he": ..., "ar": ...}, falling back to English. */
export function pickLanguage(text: Record<string, string>, lang: string) {
  return text[lang] ?? text.en ?? Object.values(text)[0] ?? ''
}
