# Estimated dates for fresh food

Milk, eggs, fruit, vegetables and meat run out or go bad, but people rarely type in a date for
them. PantryPal estimates one, and asks the user when it has passed. The calculation is in
`backend/app/recipes/shelf_life.py`.

The estimates are approximate and are not food-safety advice.

## Which items get an estimate

Items that are linked to an ingredient with a shelf life and have **no expiration date**. A date
the user enters always wins. Food that keeps for months (rice, cans, spices) gets no estimate.

## The calculation

Each fresh ingredient has two numbers in `backend/app/seed/data/ingredients.json`:

| Field | Meaning | Milk |
|---|---|---|
| `shelf_life_days` | days it keeps at home, stored as usual | 7 |
| `weekly_use` | how much a household uses a week, in the ingredient's `default_unit` | 2000 (ml) |

```
spoils_on = day added + shelf_life_days
used up   = day added + quantity / weekly_use × 7   (rounded up, at least 3 days)
clear_by  = the earlier of the two
```

| Added today | Used up | Spoils | `clear_by` | Tag afterwards |
|---|---|---|---|---|
| 1 l of milk | in 4 days | in 7 days | in 4 days | probably finished |
| 5 l of milk | in 18 days | in 7 days | in 7 days | probably expired |

If the amount can't be converted to the ingredient's unit, only the shelf life is used.

## After the date

From the day after `clear_by`, the item moves to the top of the pantry page with its tag, and the
user chooses:

- **Yes, remove it:** the item is deleted.
- **Still have it:** kept for 3, 7, 14 or 30 more days, counted from today. Then it asks again.

Nothing is removed without an answer. Until then the item doesn't count in recipes, cooking or the
shopping list's "missing" check.

## Good to know

- Recipes go by `spoils_on`, not `clear_by`: food that will be used up soon isn't urgent.
- Fresh food bought on different days stays as separate items. On the same day it's added together.
- Changing the amount works out the "used up" day again, but not the spoil date.
- Items added before this feature get an estimate the next time they're edited, counted from that day.
- Freezing isn't known: keep the item longer, or enter a date.
- The weekly amounts are the same for everyone. They could later be learned from each user's answers.
