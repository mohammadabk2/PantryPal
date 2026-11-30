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
from app.recommendations.weights import NEGATIVE_FEATURES

# Food expiring in this many days or more isn't urgent.
EXPIRING_WINDOW_DAYS = 7
# Needing this many ingredients or more counts as fully missing.
MAX_MISSING = 5
# Other users' ratings are averaged with this many imaginary ratings of 3, so that a single
# 5-star rating doesn't beat many ratings of 4.5.
NEUTRAL_RATING = 3
NEUTRAL_RATING_COUNT = 5


@dataclass(frozen=True)
class RecipeItem:
    """A recipe ingredient, and how the user's pantry covers it."""

    quantity: Decimal | None  # what the recipe needs; None means "to taste"
    optional: bool
    match: Match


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
        Feature.COST: 0.0,  # until we have prices linked to ingredients
    }


def score(values: Mapping[Feature, float], weights: Mapping[Feature, float]) -> Score:
    contributions = {
        feature: -weights[feature] * value if feature in NEGATIVE_FEATURES else weights[feature] * value
        for feature, value in values.items()
    }
    return Score(total=sum(contributions.values()), contributions=contributions)
