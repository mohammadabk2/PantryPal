"""How well a recipe suits a user right now: one function per Feature, and score() to combine them.

Nothing here touches the database, so callers load the data first. Every feature value is
between 0 and 1. Leave out ingredients the user's diet rules out (see app/recipes/diet.py)
before calling, and hide recipes that don't fit the diet: scoring doesn't check diets.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.models import Feature
from app.recipes.pantry_match import Match, Status
from app.recipes.units import NO_WEIGHTS, Unit, Weights
from app.recommendations.tuning import (
    EXPIRING_WINDOW_DAYS,
    MAX_COST,
    MAX_MISSING,
    NEGATIVE_FEATURES,
    NEUTRAL_RATING,
    NEUTRAL_RATING_COUNT,
    UNPRICED_COST,
)


@dataclass(frozen=True)
class RecipeItem:
    """A recipe ingredient, and how the user's pantry covers it."""

    quantity: Decimal | None  # what the recipe needs; None means "to taste"
    optional: bool
    match: Match
    # ILS to buy what the pantry is short of for this ingredient. 0 if nothing need be bought;
    # None if it can't be priced (no price, or the price is in an incomparable unit).
    buy_cost: float | None = None


@dataclass(frozen=True)
class Ratings:
    average: float | None  # None: nobody rated it
    count: int
    mine: int | None  # this user's own rating


@dataclass(frozen=True)
class Score:
    total: float
    # What each feature added to the total (negative if it lowered it).
    contributions: dict[Feature, float]


def _required(items: Iterable[RecipeItem]) -> list[RecipeItem]:
    """The ingredients the user must have. Optional ones and staples don't count."""
    return [i for i in items if not i.optional and i.match.status != Status.STAPLE]


def _coverage(item: RecipeItem) -> float:
    """How much of one ingredient the pantry has, from 0 to 1."""
    match item.match.status:
        case Status.HAVE | Status.STAPLE:
            return 1.0
        case Status.UNKNOWN:
            return 0.5
        case Status.NOT_ENOUGH if item.quantity and item.match.missing_quantity is not None:
            return float(1 - item.match.missing_quantity / item.quantity)
        case _:
            return 0.0


def pantry_value(items: Iterable[RecipeItem]) -> float:
    """Share of the required ingredients the pantry covers. 1 if none are required."""
    required = _required(items)
    if not required:
        return 1.0
    return sum(_coverage(i) for i in required) / len(required)


def expiring_value(items: Iterable[RecipeItem], today: date) -> float:
    """How much soon-to-expire food the recipe uses up. Optional ingredients and staples count too.

    Each ingredient's urgency goes from 1 (expires today) down to 0. They are added rather
    than averaged, so using up more food never lowers the value.
    """
    total = 0.0
    for item in items:
        if item.match.expires_on is not None:
            days_left = (item.match.expires_on - today).days
            total += max(0.0, 1 - days_left / EXPIRING_WINDOW_DAYS)
    return min(1.0, total)


def likes_value(tags: Sequence[str], tag_weights: Mapping[str, float]) -> float:
    """Average of the user's weights (-1 to 1) for the recipe's tags. 0.5 is neutral."""
    if not tags:
        return 0.5
    average = sum(tag_weights.get(t, 0.0) for t in tags) / len(tags)
    return (average + 1) / 2


def rating_value(ratings: Ratings) -> float:
    """The user's own rating, otherwise everyone's. 0.5 is neutral."""
    if ratings.mine is not None:
        stars = float(ratings.mine)
    else:
        total = (ratings.average or 0) * ratings.count + NEUTRAL_RATING * NEUTRAL_RATING_COUNT
        stars = total / (ratings.count + NEUTRAL_RATING_COUNT)
    return (stars - 1) / 4


def missing_value(items: Iterable[RecipeItem]) -> float:
    """How many required ingredients the user has to buy, out of MAX_MISSING."""
    to_buy = sum(i.match.status in (Status.MISSING, Status.NOT_ENOUGH) for i in _required(items))
    return min(1.0, to_buy / MAX_MISSING)


def item_buy_cost(
    quantity: Decimal | None,
    unit: Unit | None,
    item_match: Match,
    price: Decimal | None,
    price_unit: Unit | None,
    weights: Weights = NO_WEIGHTS,
) -> float | None:
    """ILS to buy what the pantry is short of for one ingredient (see RecipeItem.buy_cost).

    `quantity`/`unit`: what the recipe needs. `price`: ILS per one `price_unit` of the ingredient.
    `weights`: the ingredient's, so 1 tsp of cumin can be priced per kg.
    Returns 0 when nothing need be bought (have, staple, or amounts can't be compared), and None
    when the shortfall can't be priced.
    """
    if item_match.status == Status.MISSING:
        amount = quantity
    elif item_match.status == Status.NOT_ENOUGH:
        amount = item_match.missing_quantity
    else:
        return 0.0  # have, staple, unknown: nothing to buy, or can't tell
    if amount is None or unit is None:
        return 0.0  # "to taste": too little to matter, whatever the price
    if price is None or price_unit is None:
        return None  # not found in the supermarkets
    converted = weights.convert(amount, unit, price_unit)
    if converted is None:
        return None  # a different kind of unit, and the ingredient's weight for it is unknown
    return float(converted * price)


def shopping_cost(items: Iterable[RecipeItem]) -> float:
    """ILS to buy the recipe's missing ingredients (the priced, required ones).

    Unpriced ingredients are left out, so this is a lower bound. Rank by ranking_cost and show
    full_shopping_cost to the user.
    """
    return sum(i.buy_cost for i in items if not i.optional and i.buy_cost is not None)


def full_shopping_cost(items: Iterable[RecipeItem]) -> float | None:
    """shopping_cost, or None if something that must be bought has no known price.

    For showing to the user: a total that silently leaves out the lamb would be misleading.
    """
    items = list(items)
    if any(i.buy_cost is None for i in items if not i.optional):
        return None
    return shopping_cost(items)


def ranking_cost(items: Iterable[RecipeItem]) -> float:
    """shopping_cost with a guess for each unpriced ingredient, so a missing price is no advantage.

    The guess is the average of what else must be bought for the recipe, and at least
    UNPRICED_COST. Only for ranking: never show it to the user.
    """
    costs = [i.buy_cost for i in items if not i.optional]
    priced = [c for c in costs if c]  # without the 0s: nothing is bought for them
    average = sum(priced) / len(priced) if priced else 0.0
    return sum(priced) + costs.count(None) * max(average, UNPRICED_COST)


def cost_value(items: Iterable[RecipeItem]) -> float:
    """The shopping bill as a 0-to-1 value: MAX_COST or more maps to 1."""
    return min(1.0, ranking_cost(items) / MAX_COST)


def feature_values(
    items: Sequence[RecipeItem],
    tags: Sequence[str],
    ratings: Ratings,
    tag_weights: Mapping[str, float],
    today: date,
) -> dict[Feature, float]:
    return {
        Feature.PANTRY: pantry_value(items),
        Feature.EXPIRING: expiring_value(items, today),
        Feature.LIKES: likes_value(tags, tag_weights),
        Feature.RATING: rating_value(ratings),
        Feature.MISSING: missing_value(items),
        Feature.COST: cost_value(items),
    }


def score(values: Mapping[Feature, float], weights: Mapping[Feature, float]) -> Score:
    contributions = {
        feature: -weights[feature] * value if feature in NEGATIVE_FEATURES else weights[feature] * value
        for feature, value in values.items()
    }
    return Score(total=sum(contributions.values()), contributions=contributions)
