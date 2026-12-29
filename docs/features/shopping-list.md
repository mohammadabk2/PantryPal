# Shopping list

What the user needs to buy: items they typed, and ingredients their pantry is missing for a recipe.
Bought items can go straight into the pantry. The logic is in `backend/app/recipes/shopping_list.py`; the
endpoints are in `backend/app/routers/shopping_list.py`.

## How it is used

**From a recipe:**

1. On a recipe page, the user opens the window that adds its missing ingredients
   (`client/src/components/MissingIngredientsModal.tsx`).
2. They choose the servings (1 to 50) and see what the pantry is missing. Nothing is saved yet.
3. They untick anything they don't want, and add the rest to the list.

**On the shopping list page** (`client/src/pages/ShoppingList.tsx`), they can add, edit and delete items. Ticking
an item marks it bought and puts it in the pantry. Bought items stay at the bottom until cleared.

## The rules

### What a recipe is missing

This is the same check the recipe page uses (`pantry_match.py`), so the two always agree. Amounts are
first scaled to the servings.

| Pantry | Added to the list |
|---|---|
| has none | the whole amount |
| has some, but not enough | only the rest |
| has enough | nothing |
| has some, in a unit that can't be compared | nothing, as we can't tell if it's enough |

- **Never added:** optional ingredients, staples such as salt and oil, and optional ingredients the
  user's diet leaves out.
- **Swapped:** an ingredient that breaks the user's diet is replaced by its [substitute](swaps.md).
- **Expired food doesn't count** as being in the pantry. Food expiring today still does. Fresh food without
  a date goes by its [estimate](shelf-life.md).
- **Rounded up**, because a little too much is better than too little: pieces to whole ones (half a
  pepper means buying one), other units to 3 decimal places.
- An ingredient "to taste" is added with no amount.

### Merging the same item

Adding something already on the list increases that line instead of adding a second one.

- **The same item** means the same linked ingredient. For items that aren't linked, it means the same name,
  ignoring upper and lower case. A linked item never merges with an unlinked one.
- **Amounts are added up in the existing line's unit:** 500 g added to "1 kg" gives 1.5 kg. The
  ingredient's weights are used too, so onions in pieces can be added to onions in kilos.
- **Units that can't be compared** stay on separate lines.
- **An item with no amount** ("bread") adds nothing to a line that has one. A line with no amount
  takes the new amount.
- **Bought lines are never merged into.** Needing more milk starts a new line.

### Buying

- Ticking an item adds it to the pantry like adding it on the pantry page: it can merge into a
  matching pantry item, and fresh food gets an estimated date.
- An item with no amount is only marked bought, because a pantry item needs an amount.
- An item already bought isn't added to the pantry again.
- **Unticking doesn't take it out of the pantry.** Ticking it again after that adds it a second time.

## The API

All of these need login, and only see the user's own list.

| Method | Path | What it does |
|---|---|---|
| GET | `/api/me/shopping-list-items` | The list: still to buy first, then bought |
| POST | `/api/me/shopping-list-items` | Add an item, or merge it |
| GET | `/api/me/recipes/{recipe_id}/missing` | Preview what a recipe is missing. Optional `servings=`, `lang=` and `choose=egg:tofu` (repeatable) |
| POST | `/api/me/shopping-list-items/from-recipe/{recipe_id}` | Add what a recipe is missing |
| POST | `/api/me/shopping-list-items/purchase` | Mark items bought, and add them to the pantry |
| PATCH | `/api/me/shopping-list-items/{item_id}` | Change an item. `purchased` here never touches the pantry |
| DELETE | `/api/me/shopping-list-items/{item_id}` | Delete an item |
| DELETE | `/api/me/shopping-list-items/purchased` | Delete every bought item |

Adding from a recipe takes a JSON body. Every field is optional: the default is the recipe's own
servings, everything that is missing, and the first substitute for each swap.

```json
{ "servings": 6, "ingredient_ids": ["…"], "swaps": { "egg": "tofu" } }
```

Buying:

```json
{ "item_ids": ["…"], "add_to_pantry": true }
```

It returns the bought `items` and the `pantry_items` created or increased. If any id isn't on the
user's list, it returns `404` and nothing changes.

`quantity` and `unit` always go together: give both, or neither. Rows are locked while they change, so
buying the same item twice at once adds it to the pantry only once.

## Tests

`backend/tests/test_shopping_list.py` tests what is missing and merging, without a database.
`test_shopping_list_api.py` tests the endpoints, including that users can't see or change each other's lists.

## Not done yet

- **Package sizes:** the list says 300 g of rice even if shops only sell 1 kg bags.
- **Prices:** the list doesn't show what it will cost (recipes do, see [prices.md](prices.md)).
- **Meal plans:** ingredients are added one recipe at a time. Two recipes that both need the food in the
  pantry are each checked against all of it, so the list can come out too short.
