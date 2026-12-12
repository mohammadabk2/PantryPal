import type { IngredientSwaps, SwapOption } from '../api/recipes'

/** The swap the user picked for an ingredient, else its first option. */
export function chosenOption(found: IngredientSwaps, choices: Record<string, string>): SwapOption | undefined {
  return found.options.find((o) => o.ingredient.slug === choices[found.ingredient.slug]) ?? found.options[0]
}

/** "400.000 g" -> "400 g"; null amount -> `toTaste`. Never rounds a small amount down to "0". Digits stay 0-9. */
export function formatAmount(quantity: string | null, unitLabel: string | null, toTaste: string) {
  if (quantity === null || unitLabel === null) return toTaste
  const number = Number(quantity)
  const text = number >= 0.01 ? String(Math.round(number * 100) / 100) : String(number)
  return `${text} ${unitLabel}`
}
