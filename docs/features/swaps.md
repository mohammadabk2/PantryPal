# "Make it fit your diet"

When a recipe doesn't fit the user's diet, PantryPal suggests what to use instead of the ingredients
that break it, and how much. The logic is in `backend/app/recipes/swaps.py`, and the list of
substitutes is in `backend/app/seed/data/ingredient_swaps.json`.

These are suggestions only: the recipe itself never changes.

## How it is used

1. The user opens a recipe that breaks one of their dietary restrictions
   (`client/src/pages/RecipeDetail.tsx`).
2. **Make it fit your diet** lists each ingredient that is a problem, with its substitutes
   (`client/src/components/SwapSuggestions.tsx`). The first, best one is already picked.
3. The user can pick another. The whole recipe is checked again, and the page says whether it fits.
4. The ingredient list shows the pick too: "Use instead: …", and whether the pantry has it.
5. **Add missing to shopping list** and **I made this recipe** use the picks as well.

## Example

The cheese omelette for a vegan:

| Instead of | Substitutes, best first |
|---|---|
| 3 eggs | 21 g ground flaxseed, 1.5 bananas, 150 g tofu, 75 g chickpea flour |
| 2 tbsp milk | 2 tbsp of soy, oat, almond or coconut milk |
| 10 g butter | 10 g plant butter, 8 ml vegetable oil, 8 ml olive oil |
| 40 g cheddar | 40 g plant cheese |

If the user is also gluten-free, oat milk is no longer offered.

## The rules

### Which ingredients need a swap

Every ingredient that breaks one of the user's restrictions, with two special cases:

- **Optional ingredients** that a nut-, gluten- or dairy-free diet simply leaves out need no swap
  (see [scoring.md](scoring.md#before-scoring-diet)).
- **Kosher** forbids meat or poultry together with dairy, though each is fine alone. Both are listed,
  because swapping either one fixes the recipe.

### Which substitutes are offered

Only those that fit **all** of the user's restrictions. The swaps file doesn't say which diet a substitute is
for: that comes from what the substitute contains, the same check used for recipes (`diet.py`).

An ingredient with no suitable substitute is still listed, with a note that there isn't one yet.

### How much to use

Each substitute in the file gives its amount in one of three ways:

| In the file | Meaning | Example |
|---|---|---|
| nothing | the same amount | 200 ml milk → 200 ml soy milk |
| `ratio` | that many times the amount | `"ratio": "0.5"`: 100 g → 50 g |
| `per` and `use` | `use` this much for every `per` | 1 egg → 7 g flaxseed |

- With `per` and `use`, the recipe's amount is first converted to `per`'s unit, using the ingredient's weights
  if needed. If that isn't possible, the substitute isn't offered, rather than guessing.
- An ingredient "to taste" gets a substitute "to taste".
- Amounts are rounded to 3 decimal places.

### Checking the whole recipe again

Substitutes that are fine one by one can still clash: feta has no meat, but a kosher beef dish can't
have it. So the whole recipe is checked again with the user's picks, and with the first substitute
wherever they haven't picked one.

### Shopping and cooking

The [shopping list](shopping-list.md) and [cooking](cooking.md) use the substitutes instead of the
original ingredients. Both get them from `backend/app/recipes/recipe_lines.py`, so they always agree:

- The user's pick is used. If they didn't pick, it's the first substitute, the one shown as selected.
- An ingredient with no substitute stays as it is.
- If the recipe already has the substitute, the amounts are added up: 100 g of tofu in the recipe plus
  150 g instead of eggs is 250 g.

## The API

`GET /api/recipes/{recipe_id}/swaps?lang=en&choose=egg:tofu` (login required)

`choose` is the user's pick, as `original:substitute` slugs. Repeat it for more than one. A pick that
isn't one of the offered substitutes is ignored.

Response (`RecipeSwaps`), shortened:

```json
{
  "recipe_id": "…",
  "restrictions": ["vegan"],
  "ingredients": [
    {
      "ingredient": { "id": "…", "slug": "egg", "name": "Egg", "default_unit": "pcs" },
      "quantity": "3.000",
      "unit": "pcs",
      "breaks": ["vegan"],
      "options": [
        { "ingredient": { "id": "…", "slug": "ground_flaxseed", "name": "…", "default_unit": "g" },
          "quantity": "21.000", "unit": "g", "note": "…",
          "status": "missing", "missing_quantity": null, "expires_on": null, "expires_on_estimated": false }
      ]
    }
  ],
  "fits_with_swaps": true,
  "still_broken": []
}
```

- `options`: best first, and empty if nothing fits.
- `note`: how to use the substitute, in `lang`. It can be `null`.
- `status`: whether the user's pantry has it, as in the recipe's own ingredients.
- `still_broken`: the restrictions the recipe still breaks with these swaps.
- An unknown recipe gets `404`.

## Adding a substitute

Add it to `ingredient_swaps.json`, best first:

```json
{
  "ingredient": "egg",
  "swaps": [
    { "with": "tofu", "per": { "quantity": "1", "unit": "pcs" }, "use": { "quantity": "50", "unit": "g" } }
  ]
}
```

Both ingredients must be in `ingredients.json`. An optional `note` needs all three languages. The rules
aren't stored in the database, but restart the server, as it reads the file once. `python -m app.seed`
and the tests report mistakes such as an unknown ingredient.

## Tests

`backend/tests/test_swaps.py` tests the logic and the real swaps file without a database, including that every
seeded recipe ingredient that breaks a diet has a substitute. `test_swaps_api.py` tests the endpoint, and
that shopping and cooking use the swaps.

## Not done yet

- **Picks aren't saved:** they are forgotten when the user leaves the page.
- **No way to keep the original:** every ingredient that breaks the diet and has a substitute is swapped. For
  a kosher user, a dish with meat and dairy gets both swapped, though one would be enough.
- **Ranking and costs ignore them:** recipe cards use the original ingredients.
- **The pantry isn't considered:** the best substitute comes first, even if the user has another one at home.
