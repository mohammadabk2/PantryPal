# Ingredient swaps

When a recipe doesn't fit the user's diet, PantryPal suggests substitutes for the ingredients
that break it (flaxseed instead of egg, tamari instead of soy sauce), with the amount to use, and
checks that the recipe fits once they're swapped. The recipe itself is never changed.

| Part | Where |
|---|---|
| The rules | `backend/app/seed/data/ingredient_swaps.json` |
| Their shape | `IngredientSwapsSeed` in `backend/app/seed/schema.py` |
| The logic (no database) | `backend/app/recipes/swaps.py` |
| Endpoint | `GET /api/recipes/{id}/swaps` in `backend/app/routers/recipes.py` |
| On the recipe page | `client/src/components/SwapSuggestions.tsx` |

## How it is used

A recipe page that doesn't fit the user's diet shows **Make it fit your diet** under the
"Doesn't fit your diet" notice. For each ingredient that breaks it:

- what it breaks ("Not vegan"),
- the substitutes that fit, each with its amount and how to use it. The first one is picked; the
  user can pick another,
- and in the ingredient list, under that ingredient: "Use instead: Firm tofu 150 g".

At the end, the page says whether the recipe fits with the picked swaps, or what it still breaks.
Each pick is checked again by the server.

## The rules file

One entry per ingredient, its substitutes best first:

```json
{
  "ingredient": "egg",
  "swaps": [
    {"with": "ground_flaxseed",
     "per": {"quantity": "1", "unit": "pcs"},
     "use": {"quantity": "7", "unit": "g"},
     "note": {"en": "For baking: mix each 7 g with 3 tbsp water…", "he": "…", "ar": "…"}}
  ]
}
```

| Field | Meaning |
|---|---|
| `ingredient`, `with` | ingredient slugs from `ingredients.json` |
| neither `ratio` nor `per`/`use` | the same amount, in the recipe's unit (milk → soy milk) |
| `ratio` | that many times the amount, in the recipe's unit (parmesan → nutritional yeast: `0.5`) |
| `per` + `use` | when the unit changes: `use` for every `per` of the original (1 egg → 7 g flaxseed) |
| `note` | optional; how to use it, in every language |

Today: 38 substitutes for 24 ingredients, covering every ingredient in the seed recipes that
breaks some diet. 18 ingredients were added to `ingredients.json` for them (tofu, plant milks,
tamari, gluten-free pasta and flour, quinoa, seeds, ...).

**Which diets a substitute fits isn't written in the file.** It's worked out from the
substitute's `contains`, the same way `diet.py` decides whether a recipe fits. So oat milk
(which contains gluten) is offered to a vegan, but not to someone who is also gluten-free.

The file isn't stored in the database: `swaps.py` reads it once and keeps it. `python -m app.seed`
checks it (shape, and that every slug is a known ingredient), so a typo fails there, not when a
user opens a recipe.

## The rules in code

For each recipe ingredient (`suggest_swaps` in `swaps.py`):

1. **Does it break the diet?** If it contains something the user's diet forbids. Kosher also
   breaks when a recipe has both meat and dairy: then both the meat and the dairy ingredients
   count, since swapping either fixes it.
2. **Optional ingredients the diet already leaves out** (nut-, gluten-, dairy-free; see
   [scoring.md](scoring.md#before-scoring-diet)) need no swap. For vegan, vegetarian, halal and
   kosher, leaving out isn't enough, so optional ones get swaps too.
3. **Which substitutes fit:** the ones that break none of the user's restrictions, all together.
4. **The amount** is worked out for this recipe. If it can't be (the rule is per gram and the
   recipe has butter in tablespoons), that substitute isn't offered: better than guessing.
   "To taste" stays "to taste". Amounts are rounded to 0.001.
5. **The whole recipe is checked again** with `diet.py`, with the picked substitute of each
   ingredient (else the first). This catches what checking substitutes one by one misses: feta
   is kosher alone, but swapped for the cheese in a beef chili it's still meat with dairy.

Nothing passed in is changed; the result is a separate, read-only description.

With the seed data, every recipe that breaks a diet fits it with swaps:

| Diet | Recipes that don't fit | Fit with swaps |
|---|---|---|
| Vegan | 18 | 18 |
| Gluten-free | 8 | 8 |
| Vegetarian | 7 | 7 |
| Dairy-free | 7 | 7 |
| Kosher | 2 | 2 |
| Halal | 1 | 1 |
| Nut-free | 0 (nuts are always optional, so left out) | |

## The API

`GET /api/recipes/{recipe_id}/swaps?lang=he&choose=egg:tofu` (login required)

- `lang`: language for names and notes (default: the user's).
- `choose`: optional, repeatable: the user's picks, `original:substitute`. A pick that isn't one
  of the options is ignored.

```json
{
  "recipe_id": "…",
  "restrictions": ["vegan"],
  "ingredients": [{
    "ingredient": {"slug": "egg", "name": "ביצה", "…": "…"},
    "quantity": "3.000", "unit": "pcs",
    "breaks": ["vegan"],
    "options": [
      {"ingredient": {"slug": "ground_flaxseed", "name": "זרעי פשתן טחונים", "…": "…"},
       "quantity": "21.000", "unit": "g",
       "note": "לאפייה: מערבבים כל 7 גרם (כף) עם 3 כפות מים ומחכים 5 דקות."}
    ]
  }],
  "fits_with_swaps": true,
  "still_broken": []
}
```

`ingredients` is empty when the recipe fits already. An unknown recipe gets `404`.

## Tests

- `backend/tests/test_swaps.py` (no database, 41 tests): the rules file (known slugs, every swap
  helps some diet, units, coverage of the seed recipes, broken files rejected), finding what
  breaks the diet (kosher included), fitting all restrictions, amounts, re-checking the whole
  recipe with the user's picks, and that nothing is changed.
- `backend/tests/test_swaps_api.py` (real database, each test rolled back, 10 tests): the
  endpoint, languages, picks, login, and that the stored recipe is unchanged. Needs the seed.

## Not done yet

- **Swapped recipe in the rest of the app:** the pantry check, "missing ingredients" and the
  shopping list still use the original ingredients, not the picked substitutes.
- **Remembering picks:** they're lost when the page closes.
- **Hidden recipes:** recipes that don't fit are still hidden from the list. They could be shown
  as "fits with swaps".
