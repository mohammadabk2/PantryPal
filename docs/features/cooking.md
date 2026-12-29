# "I made this recipe"

When the user cooks a recipe, PantryPal takes the ingredients it used out of their pantry, so
the pantry stays close to what is really at home. The calculation is in
`backend/app/recipes/cook_recipe.py`; the endpoint is in `backend/app/routers/recipes.py`.

## How it is used

1. On a recipe page, the user presses **I made this recipe** (`client/src/pages/RecipeDetail.tsx`).
2. A window opens (`client/src/components/CookRecipeModal.tsx`). It starts at the recipe's own
   number of servings; `−` and `+` change it (1 to 50), and the ingredient amounts change with it.
3. **Confirm** sends `POST /api/me/recipes/{id}/cook?lang=he` with `{ "servings": 6 }`.
4. The page says the pantry was updated and loads the recipe again, so the ingredient
   statuses (have, not enough, missing) match the new pantry.

If saving fails, the window stays open with an error, so the user can try again.

## The rules

### Which ingredients

The same ones the recipe page shows. Optional ingredients the user's diet leaves out
(see [scoring.md](scoring.md#before-scoring-diet)) are not taken. Ingredients with no amount
("to taste") take nothing. An ingredient that breaks the user's diet is replaced by its
[substitute](swaps.md), so a vegan who used tofu instead of eggs has tofu taken.

### How much

Each amount is scaled to the servings cooked:

```
amount = recipe amount × servings cooked ÷ recipe servings
```

A recipe for 4 that needs 200 g of rice takes 300 g for 6 servings.

### From which pantry items: FEFO

**First Expired, First Out.** An ingredient is taken from the pantry item that expires soonest,
then the next one; items with no expiration date are used last. This uses food before it goes
bad, which is PantryPal's main goal.

Example: the recipe needs 1.5 l of milk, and the pantry has three 1 l cartons.

| Carton | Expires | Before | After |
|---|---|---|---|
| A | 14 Dec | 1 l | removed |
| B | 20 Dec | 1 l | 0.5 l |
| C | no date | 1 l | 1 l |

### Which pantry items count

The same rules as the recipe page (`pantry_match.py`):

- **Only items linked to an ingredient.** An item called "carrot" that isn't linked to the
  *carrot* ingredient isn't seen. The pantry card shows "Matched to: …" when an item is linked.
- **Expired items are never used.** An item can still be used on its expiration date. Fresh food
  without a date goes by its [estimate](shelf-life.md), and isn't used while it waits to be checked.
- **Units are converted** through `units.py` (250 g out of a 1 kg bag leaves 0.75 kg). Mass,
  volume and count are compared through the ingredient's weights where it has them: 1 tsp of
  cumin (2.1 g) comes out of a 50 g jar, 2 onions (150 g each) out of a 1 kg bag. Without a
  weight they can't be compared: olive oil stored as "6 pcs" can't give "2 tbsp", so nothing is
  taken from it.

### Quantities

- Never more than an item has, and never below zero.
- Rounded to 3 decimal places, like the `pantry_items.quantity` column.
- An item that reaches 0 is deleted (the column only allows quantities above 0).
- If the same ingredient appears twice in a recipe, both amounts are taken.

### What the pantry didn't have

Cooking never fails because the pantry was short. It takes what there is, and the response
lists the rest in `not_taken`: ingredients not in the pantry, not enough of them, or in units
that can't be compared.

This doesn't mean the user is missing food: they cooked the recipe, so they had it. It means
the pantry **records** didn't have it (not added, not linked, or stored in another unit). The
page shows it as a gentle note: "These weren't in your pantry, so they weren't updated: …".

### Learning from it

Every cook also teaches the recommender: the user's feature weights move toward what made this
recipe different from the others they could have made, and the cook is saved in `cook_history`.
This happens before the pantry is updated, in the same transaction. Rating the recipe 1 or 2
stars undoes it. See [scoring.md](scoring.md#learning-the-weights).

## The API

`POST /api/me/recipes/{recipe_id}/cook?lang=en` (login required)

Request (`CookRequest`):

```json
{ "servings": 6, "swaps": { "egg": "tofu" } }
```

`swaps` is optional: the user's picks. Without a pick, the first substitute is used.

Response (`CookResult`):

```json
{
  "recipe_id": "…",
  "servings": 6,
  "pantry_items": [
    { "id": "…", "name": "Flour", "unit": "kg", "used": "0.375", "left": "0.625" },
    { "id": "…", "name": "Milk", "unit": "l", "used": "1.000", "left": "0.000" }
  ],
  "not_taken": [
    { "ingredient": { "id": "…", "slug": "egg", "name": "Egg", "default_unit": "pcs" },
      "quantity": "2.000", "unit": "pcs" }
  ],
  "learned": { "expiring": 0.07, "pantry": -0.03 }
}
```

- `pantry_items`: only the items that changed, in each item's own unit. `left: 0` means it was removed.
- `not_taken`: amounts in the recipe's unit, scaled to the servings. Names are in `lang`
  (the language the app is showing), else the user's preferred language.
- `learned`: how much this cook moved each feature weight; only the ones that moved.
- `servings` outside 1–50 gets `422`; an unknown recipe gets `404`.

The user's pantry rows are locked while they are updated, and everything is saved in one
transaction: two quick presses can't take the same food twice, and a failure changes nothing.

## Tests

`backend/tests/test_cook_recipe.py` tests the calculation without a database: scaling, unit
conversion, FEFO order, expired items, rounding, never going negative, and `not_taken`.
`test_cook_learning_api.py` tests the learning and the undo through the endpoint.

## Not done yet

- **Basic ingredients in the note:** oil, salt and spices are listed in the "weren't in your
  pantry" note even though the app assumes the user has them. They could be left out of it.
- **Unlinked items:** nothing warns the user when they add a pantry item without linking it,
  so recipes don't see it. A warning, or linking by name, would help.
- **Undo:** there is no way to undo "I made this recipe" yet (a low rating only undoes what it taught).
