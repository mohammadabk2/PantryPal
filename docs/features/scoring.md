# Recipe scoring

How PantryPal decides which recipes suit a user best. The code is in
`backend/app/recommendations/` (`scoring.py` for the formulas, `weights.py` for the user's stored
weights, `tuning.py` for the fixed knobs, `learning.py` and `history.py` for learning the weights).
It is served by `GET /api/recipes/recommendations`.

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
They are learned from what the user cooks (see [Learning the weights](#learning-the-weights)), and
the user can also set them by hand in Settings.

## Each feature

**Required ingredients** below means not optional and not a staple (salt, oil, ...).

### pantry
Average coverage of the required ingredients. Each one counts as:

| Pantry status | Coverage |
|---|---|
| have, staple | 1 |
| not enough | the share the pantry has (e.g. 150 g of 200 g = 0.75) |
| unknown (units can't be compared, e.g. pcs vs g with no piece weight) | 0.5 |
| missing | 0 |

No required ingredients → 1. Expired pantry items don't count (the expiration day itself still does).

### expiring
Each ingredient the pantry has with an expiration date (the user's own, or [estimated](shelf-life.md)
for fresh food) gets an urgency:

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
A bill of 60 ILS or more counts as fully expensive. Each ingredient's price is the median of what
its products really cost at Rami Levy and Shufersal (see [prices.md](prices.md)). The bill is also
returned as `estimated_cost` for the UI, which is `null` (shown as N/A) if anything to buy has no price.

For the ranking only, an ingredient with no price is given a guess, so that not knowing a price
doesn't make a recipe look cheaper: the average of what else must be bought for the recipe, and at
least 5 ILS (`UNPRICED_COST`). Ingredients "to taste" cost 0, with or without a price.

If no prices are loaded at all, cost is 0 for every recipe. Otherwise it would be only guesses, and
the user's `cost` weight would be learned from them.

## Example

A recipe with 4 required ingredients. The user has 3; one of them expires in 2 days.
The missing one has no known price. No tag weights, no ratings, default weights:

| Feature | Value | × weight | |
|---|---|---|---|
| pantry | 3/4 = 0.75 | 1.0 | +0.75 |
| expiring | 1 − 2/7 = 0.71 | 1.5 | +1.07 |
| likes | 0.5 | 1.0 | +0.50 |
| rating | 0.5 | 0.8 | +0.40 |
| missing | 1/5 = 0.2 | 0.5 | −0.10 |
| cost | 5/60 = 0.08 | 0.3 | −0.03 |
| **score** | | | **2.60** |

## Learning the weights

The defaults are a guess. Each user's weights move toward what they actually cook.

**When:** every "I made this recipe" ([cooking.md](cooking.md)). The values are worked out
**before** the pantry is updated, so they describe the pantry the user chose with.

**Compared with what:** the other recipes the user could realistically have made: those that fit
their diet and that their pantry covers at least half of (`MAKEABLE_PANTRY_MIN`). If none qualify,
all recipes that fit the diet are used. For each feature:

```
gap    = cooked recipe's value − average value of the alternatives
change = LEARNING_RATE × gap        (× −1 for missing and cost)
```

So someone who keeps cooking what uses up expiring food, when other recipes were ready to cook,
gets a higher `expiring` weight and lower `pantry` and `missing` weights. A feature that every
recipe scores the same on doesn't move. One cook moves a weight by about 0.05–0.1; a habit shows
after 5–10 cooks. Weights stay between `FEATURE_WEIGHT_MIN` and `FEATURE_WEIGHT_MAX`.

**Why only makeable recipes:** people nearly always cook something their pantry mostly covers.
Compared with *every* recipe (on average only about a third at home), almost any cook looks like
"loves using the pantry", and `pantry` and `missing` would creep up for everyone. A simulation in
`test_learning.py` shows it: a user with no preference drifts about +1 on both against every
recipe, and stays within 0.1 against makeable ones.

**Undo:** each cook is saved in `cook_history` with the exact change it made. Rating the recipe
1 or 2 stars (`UNDO_RATING_MAX`) undoes that recipe's latest cook, once. The cook stays in the
history, marked `reverted`.

**By hand:** Settings → "What we've learned from your cooking" shows each weight against its
default, with a reset for each and for all, and sliders. Learning carries on from a value set by
hand.

**Only from cooking:** ratings already feed the `rating` feature, so learning weights from them
would count them twice. Clicks and views are too noisy.

**Demo:** `python -m app.demo` simulates a user cooking and writes a PDF report to `docs/reports/`
(see `backend/app/demo/README.md`).

## Settings to tune

In `backend/app/recommendations/`:

| Setting | Value | File |
|---|---|---|
| `EXPIRING_WINDOW_DAYS` | 7 | `tuning.py` |
| `MAX_MISSING` | 5 | `tuning.py` |
| `MAX_COST` | 60 | `tuning.py` |
| `UNPRICED_COST` | 5 | `tuning.py` |
| `NEUTRAL_RATING`, `NEUTRAL_RATING_COUNT` | 3, 5 | `tuning.py` |
| `DEFAULT_FEATURE_WEIGHTS` | see table above | `tuning.py` |
| `LEARNING_RATE` | 0.2 | `tuning.py` |
| `FEATURE_WEIGHT_MIN`, `FEATURE_WEIGHT_MAX` | 0.1, 3.0 | `tuning.py` |
| `MAKEABLE_PANTRY_MIN` | 0.5 | `tuning.py` |
| `UNDO_RATING_MAX` | 2 | `tuning.py` |

Tests: `backend/tests/test_scoring.py` and `test_recommendations.py` (scoring),
`test_learning.py` (the learning rules and simulations), `test_cook_learning_api.py` and
`test_feature_weights_api.py` (learning and the weights through the API).
