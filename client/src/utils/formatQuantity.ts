/**
 * "400.000" -> "400", "0.250" -> "0.25". Never rounds a small amount down to "0".
 * Digits stay 0-9 in every language, like the rest of the app.
 */
export function formatQuantity(quantity: string | number) {
  const number = Number(quantity)
  return number >= 0.01 ? String(Math.round(number * 100) / 100) : String(number)
}
