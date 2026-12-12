import { apiFetch } from './client'
import type { Ingredient } from './ingredients'
import type { Unit } from './pantryItems'
import type en from '../locales/en/translation.json'

export type Restriction = keyof typeof en.restrictions
export type IngredientStatus = keyof typeof en.recipe.status

// These mirror backend/app/schemas/recipe.py
export interface RecipeSummary {
  id: string
  slug: string
  title: string
  servings: number
  total_minutes: number
  image_url: string | null
  tags: string[]
  /** The user's restrictions this recipe breaks. Empty means it fits their diet. */
  broken_restrictions: Restriction[]
  /** Names of optional ingredients removed because of the user's diet. */
  leave_out: string[]
}

export interface RecipeIngredient {
  ingredient: Ingredient
  quantity: string | null // null means "to taste"
  unit: Unit | null
  optional: boolean
  note: string | null
  status: IngredientStatus
  missing_quantity: string | null // for not_enough, in `unit`
  expires_on: string | null
}

export interface Recipe extends RecipeSummary {
  steps: string[]
  ingredients: RecipeIngredient[]
  rating: { average: number | null; count: number; mine: number | null }
}

/** Recipes that fit the user's diet (the server leaves out the others by default). */
export function getRecipes(lang: string) {
  return apiFetch<RecipeSummary[]>(`/recipes?${new URLSearchParams({ lang })}`)
}

export function getRecipe(id: string, lang: string) {
  return apiFetch<Recipe>(`/recipes/${encodeURIComponent(id)}?${new URLSearchParams({ lang })}`)
}

export function rateRecipe(id: string, rating: number) {
  return apiFetch<{ rating: number }>(`/me/recipes/${encodeURIComponent(id)}/rating`, {
    method: 'PUT',
    body: { rating },
  })
}

export function deleteRating(id: string) {
  return apiFetch<void>(`/me/recipes/${encodeURIComponent(id)}/rating`, { method: 'DELETE' })
}

/** "I made this recipe": takes the ingredients for this many servings out of the user's pantry. */
export function cookRecipe(id: string, servings: number) {
  return apiFetch<void>(`/me/recipes/${encodeURIComponent(id)}/cook`, {
    method: 'POST',
    body: { servings },
  })
}
