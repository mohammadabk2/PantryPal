# Shopping list (C2)

A shopping list connected to the user's pantry and the recipes. The user adds items by hand, or
adds what their pantry lacks for a recipe; ticking an item off moves it into the pantry. Later
it will feed price comparison (B3/B4) and the weekly meal plan.

| Part | Where |
|---|---|
| Table | `backend/app/models/shopping_list_item.py`, migration `e5f1a3b7c902` |
| Logic (no database) | `backend/app/recipes/shopping_list.py` |
| Endpoints | `backend/app/routers/shopping_list.py` |
| Schemas | `backend/app/schemas/shopping_list_item.py` |
| Page | `client/src/pages/ShoppingList.tsx` (`/shopping-list`) |
| One line of the list | `client/src/components/ShoppingListItemRow.tsx` |
| Recipe preview window | `client/src/components/MissingIngredientsModal.tsx` |

## How it is used

**On the shopping list page:**

- Add an item: a name, and a quantity with a unit, or no amount at all ("bread"). While typing,
  matching ingredients are suggested; picking one links the item (see [Linking](#linking)).
- Edit an item's amount (and the name, for items not linked to an ingredient), or delete it.
- Tick an item off when it's bought: it moves to **Bought** and goes into the pantry.
- **Clear bought items** removes everything already bought.

**On a recipe page:** **Add missing to shopping list** opens a preview. The user picks how many
servings they'll make, sees what their pantry lacks for them, unticks anything they don't want,
and adds the rest.

## What a recipe is missing

Worked out by `pantry_match`, the same check the recipe page shows, so the list and the page
never disagree:

| On the recipe page | Added to the list |
|---|---|
| Missing | the whole amount |
| Not enough | only what's missing (needs 4 eggs, has 1: 3 eggs) |
| In your pantry | nothing |
| Check the amount (units can't be compared) | nothing: the user has some, and we can't tell if it's enough |
| Basic ingredient (salt, oil, ...) | nothing |
| Optional, or left out by the user's diet | nothing |

The same pantry rules apply: only pantry items linked to an ingredient count, expired items
don't count (an item can still be used on its expiration date), and units are converted
through `units.py` (needs 500 g of flour, has 0.2 kg: 300 g).

Amounts are scaled to the servings chosen and **rounded up**, since it's better to buy a little
more than too little: pieces to whole ones (half a pepper means buying one), other units to
0.001.

Adding the same recipe twice adds its amounts twice, for cooking it twice.

## Duplicates

Adding an item that's already on the list, and not bought yet, merges into that line instead
of adding a second one:

- **Same item:** the same ingredient (even if the names differ, "Eggs" and "ביצים"), or for
  items with no ingredient, the same name in any case (" bread" and "Bread").
- **Amounts are added up in the line's unit:** 1 kg + 250 g = 1.25 kg.
- **Units that can't be compared stay separate lines:** "1 pcs" of flour and "250 g" of flour.
- **No amount adds nothing:** "bread" merged into "2 pcs bread" stays 2 pcs. A line with no
  amount takes the new one.
- **Bought lines are never merged into:** buying again starts a new line.

The user's open lines are locked while an item is added, so two requests at once can't both
add a line for the same item.

## Buying

Ticking an item off (`POST /purchase`) marks it bought and adds it to the pantry, the same way
as adding it on the pantry page: merged into a pantry item with the same name, unit and
expiration date, if there is one.

- The pantry item is linked to the same ingredient, so recipes see it right away.
- Items with no amount ("bread") can't go into the pantry, which needs one: they are only
  marked bought, and the page says so.
- An item already bought isn't added to the pantry again.
- Unticking an item only unmarks it: what went into the pantry stays there.
- Bought items have no expiration date in the pantry; the user can add one there.

## Linking

An item linked to an ingredient:

- merges with the same ingredient from recipes,
- goes into the pantry linked, so recipes see it,
- is shown by the ingredient's name in the language the app shows now, whatever language it
  was added in. Its own name isn't edited for that reason.

## The API

All need login and only see the user's own items (others get `404`).

| Method and path | Does |
|---|---|
| `GET /api/me/shopping-list-items` | The list: to buy first, then bought; by when added, then by name |
| `POST /api/me/shopping-list-items` | Add an item (merged if already there). `201` |
| `PATCH /api/me/shopping-list-items/{id}` | Change name, amount, ingredient, or `purchased` (tick only) |
| `DELETE /api/me/shopping-list-items/{id}` | Delete an item. `204` |
| `POST /api/me/shopping-list-items/purchase` | Mark items bought and add them to the pantry |
| `DELETE /api/me/shopping-list-items/purchased` | Remove every bought item. `204` |
| `GET /api/me/recipes/{id}/missing?servings=6&lang=he` | What the pantry lacks for a recipe. Saves nothing |
| `POST /api/me/shopping-list-items/from-recipe/{id}?lang=he` | Add a recipe's missing ingredients |

Add an item:

```json
{ "name": "Milk", "quantity": "1", "unit": "l", "ingredient_id": null }
```

Quantity and unit are given together or not at all (`422` otherwise).

Add from a recipe (both fields optional: the recipe's servings, and every missing ingredient):

```json
{ "servings": 6, "ingredient_ids": ["…", "…"] }
```

Buy:

```json
{ "item_ids": ["…", "…"], "add_to_pantry": true }
```

The answer lists the items now bought and the pantry items created or increased.

## The table

`shopping_list_items`: one row per line of a user's list.

| Column | |
|---|---|
| `id` | UUID |
| `user_id` | the owner; deleting the user deletes their list |
| `name` | as typed, or the ingredient's name in the language shown when it was added |
| `quantity`, `unit` | both set ("500 g") or both null (any amount). Quantity above 0 |
| `ingredient_id` | nullable; deleting the ingredient unlinks the line |
| `purchased`, `purchased_at` | ticked off in the shop, and when |
| `created_at`, `updated_at` | |

## Tests

- `backend/tests/test_shopping_list.py` (no database): missing amounts, scaling, rounding, expired
  items, unit conversion, staples and optional ingredients, merging, request validation.
- `backend/tests/test_shopping_list_api.py` (real database, each test rolled back): CRUD,
  missing quantities, expired ingredients, unit conversions, duplicates, buying into the pantry,
  clearing, and user data isolation. Skipped when the database isn't running.

## Not done yet

- **Package sizes:** the list says "300 g of flour", not "one 1 kg bag". This comes with price
  comparison (B3/B4), which knows what shops sell.
- **Meal plan:** adding the missing ingredients of a whole week's plan at once.
- **Expiration dates for bought items:** asking for one when an item is ticked off, or
  estimating it.
- **Undo:** unticking doesn't take the item back out of the pantry.
