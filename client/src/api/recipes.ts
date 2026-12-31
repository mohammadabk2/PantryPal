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
  expires_on_estimated: boolean // our guess, not a date the user entered
}

export interface Recipe extends RecipeSummary {
  steps: string[]
  ingredients: RecipeIngredient[]
  rating: { average: number | null; count: number; mine: number | null }
}

/** The factors a recipe is scored on, mirroring Feature in backend/app/models/user_feature_weight.py. */
export const FEATURES = ['pantry', 'expiring', 'likes', 'rating', 'missing', 'cost'] as const
export type Feature = (typeof FEATURES)[number]

export interface RecipeScore {
  total: number
  /** What each factor added to the total (negative if it lowered it). */
  contributions: Partial<Record<Feature, number>>
}

/** A recipe from /recipes/recommendations: a summary plus why it was ranked where it is. */
export interface RecipeRecommendation extends RecipeSummary {
  score: RecipeScore
  /** ILS to buy the ingredients the pantry is missing, at supermarket prices. 0 if nothing to buy;
   * null if any of them has no known price. */
  estimated_cost: number | null
}

/** Recipes that fit the user's diet (the server leaves out the others by default). */
export function getRecipes(lang: string) {
  return apiFetch<RecipeSummary[]>(`/recipes?${new URLSearchParams({ lang })}`)
}

/** Recipes that fit the user's diet, ranked by their personalized score (highest first). */
export function getRecommendations(lang: string, limit = 20) {
  return apiFetch<RecipeRecommendation[]>(
    `/recipes/recommendations?${new URLSearchParams({ lang, limit: String(limit) })}`,
  )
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

// Ingredient swaps. These mirror RecipeSwaps in backend/app/schemas/recipe.py.

/** A substitute for one ingredient, with the amount to use instead. */
export interface SwapOption {
  ingredient: Ingredient
  quantity: string | null // null when the original is "to taste"
  unit: Unit | null
  note: string | null // how to use it, in the requested language
  // The user's pantry compared with this amount, like RecipeIngredient's.
  status: RecipeIngredient['status']
  missing_quantity: string | null
  expires_on: string | null
  expires_on_estimated: boolean
}

/** A recipe ingredient that breaks the user's diet, and what can replace it. */
export interface IngredientSwaps {
  ingredient: Ingredient
  quantity: string | null // as the recipe has it
  unit: Unit | null
  breaks: Restriction[]
  options: SwapOption[] // best first; empty when nothing fits
}

export interface RecipeSwaps {
  recipe_id: string
  restrictions: Restriction[]
  ingredients: IngredientSwaps[]
  /** The recipe checked again with the chosen (else first) swap of each ingredient. */
  fits_with_swaps: boolean
  still_broken: Restriction[]
}

/** The user's picks: original ingredient slug -> substitute slug. The rest use their first swap.
 * The original's own slug keeps it. */
export type SwapChoices = Record<string, string>

/** Adds the picks to a query string, as `choose=egg:tofu`. */
export function appendChoices(query: URLSearchParams, choices: SwapChoices) {
  for (const [original, substitute] of Object.entries(choices)) query.append('choose', `${original}:${substitute}`)
}

/**
 * Substitutes that make a recipe fit the user's diet. Changes nothing.
 */
export function getRecipeSwaps(id: string, lang: string, choices: SwapChoices = {}) {
  const query = new URLSearchParams({ lang })
  appendChoices(query, choices)
  return apiFetch<RecipeSwaps>(`/recipes/${encodeURIComponent(id)}/swaps?${query}`)
}

/** One pantry item that cooking took food from. `used` and `left` are in `unit`. */
export interface CookedPantryItem {
  id: string
  name: string
  unit: Unit
  used: string
  left: string // "0.000" means the item ran out and was removed
}

/** Part of an ingredient the pantry didn't have, scaled to the servings made. */
export interface NotTakenIngredient {
  ingredient: Ingredient
  quantity: string
  unit: Unit // the recipe's unit
}

export interface CookResult {
  recipe_id: string
  servings: number
  pantry_items: CookedPantryItem[] // only the items that changed
  not_taken: NotTakenIngredient[] // missing, not enough, or units that can't be compared
}

/**
 * "I made this recipe": takes the ingredients for this many servings out of the user's pantry.
 * Substitutes are taken instead of ingredients that break the user's diet, by their `swaps`.
 * `lang` is the language the app is showing, for the ingredient names in the result.
 */
export function cookRecipe(id: string, servings: number, lang: string, swaps: SwapChoices = {}) {
  const query = new URLSearchParams({ lang })
  return apiFetch<CookResult>(`/me/recipes/${encodeURIComponent(id)}/cook?${query}`, {
    method: 'POST',
    body: { servings, swaps },
  })
}
