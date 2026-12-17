# Recipe scoring

How PantryPal decides which recipes suit a user best. The code is in
`backend/app/recommendations/` (`scoring.py` for the formulas, `weights.py` for the user's stored
weights, `tuning.py` for the fixed knobs). It is served by `GET /api/recipes/recommendations`.

## Before scoring: diet

Scoring doesn't check diets. That happens first, in `backend/app/recipes/diet.py`:

- **Vegan, vegetarian, halal, kosher:** a recipe is hidden if any ingredient breaks the rule,
  even an optional one.
  A vegan version of a recipe is a separate recipe in the seed (`vegan_malabi`,
  `vegan_overnight_oats`, `vegan_chickpea_omelette`), so vegans see it instead of the original.
- **Nut-, gluten- and dairy-free:** optional ingredients that break the rule are left out of the
  recipe (and listed in `leave_out`). If a required one breaks it, the recipe is hidden.

Hidden recipes can still be opened by direct link, marked as not fitting, with substitutes that
make them fit (see [swaps.md](swaps.md)).

## The formula

```
score = Σ weight[feature] × value[feature]
```

Every value is between 0 and 1. **Missing** and **cost** count against the recipe (their
weighted value is subtracted).

| Feature | Value | Default weight |
|---|---|---|
| pantry | share of required ingredients the pantry covers | 1.0 |
| expiring | how much soon-to-expire food the recipe uses up | **1.5** |
| likes | how much the user likes the recipe's tags | 1.0 |
| rating | the user's rating, or everyone's | 0.8 |
| missing | how many ingredients the user must buy | −0.5 |
| cost | price of what they must buy | −0.3 |

Expiring has the highest weight because reducing food waste is the app's main goal.
Weights are stored per user in `user_feature_weights` only when they differ from the default.

## Each feature

**Required ingredients** below means not optional and not a staple (salt, oil, ...).

### pantry
Average coverage of the required ingredients. Each one counts as:

| Pantry status | Coverage |
|---|---|
| have, staple | 1 |
| not enough | the share the pantry has (e.g. 150 g of 200 g = 0.75) |
| unknown (units can't be compared, e.g. pcs vs g) | 0.5 |
| missing | 0 |

No required ingredients → 1. Expired pantry items don't count (the expiration day itself still does).

### expiring
Each ingredient the pantry has with an expiration date gets an urgency:

```
urgency = max(0, 1 − days_left / 7)
```

Expires today → 1, in 3 days → 0.57, in 7 days or later → 0. The urgencies are **added up
and capped at 1**, not averaged, so using up more expiring food never lowers the score.
Optional ingredients and staples count here.

### likes
Average of the user's tag weights (−1 to 1) for the recipe's tags, moved to 0–1:
`(average + 1) / 2`. Tags the user has no weight for count as 0. No tags → 0.5 (neutral).

### rating
If the user rated the recipe, their rating is used. Otherwise everyone's average, pulled towards
3 stars by adding 5 imaginary ratings of 3, so one 5-star rating doesn't beat many 4.5s:

```
stars = (average × count + 3 × 5) / (count + 5)
value = (stars − 1) / 4
```

Nobody rated it → 3 stars → 0.5 (neutral).

### missing
Required ingredients that are missing or not enough, out of 5: `min(1, to_buy / 5)`.
Five or more counts as fully missing.

### cost
The ingredients the user must buy, priced and summed, as a 0–1 value: `min(1, bill / 60)`.
A bill of 60 ILS or more counts as fully expensive. Prices are one curated value per ingredient
(`ingredient_prices`, in ILS per unit); an ingredient with no price adds nothing, so partial
coverage still gives a signal. The raw bill is also returned as `estimated_cost`, for the UI.

## Example

A recipe with 4 required ingredients. The user has 3; one of them expires in 2 days.
No tag weights, no ratings, default weights:

| Feature | Value | × weight | |
|---|---|---|---|
| pantry | 3/4 = 0.75 | 1.0 | +0.75 |
| expiring | 1 − 2/7 = 0.71 | 1.5 | +1.07 |
| likes | 0.5 | 1.0 | +0.50 |
| rating | 0.5 | 0.8 | +0.40 |
| missing | 1/5 = 0.2 | 0.5 | −0.10 |
| cost | 0 | 0.3 | 0 |
| **score** | | | **2.62** |

## Settings to tune

In `backend/app/recommendations/`:

| Setting | Value | File |
|---|---|---|
| `EXPIRING_WINDOW_DAYS` | 7 | `tuning.py` |
| `MAX_MISSING` | 5 | `tuning.py` |
| `MAX_COST` | 60 | `tuning.py` |
| `NEUTRAL_RATING`, `NEUTRAL_RATING_COUNT` | 3, 5 | `tuning.py` |
| `DEFAULT_FEATURE_WEIGHTS` | see table above | `tuning.py` |

Tests: `backend/tests/test_scoring.py`.
