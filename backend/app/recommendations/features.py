"""Turning one recipe into its feature values for one user.

Shared by the recommender (ranking) and learning (comparing a cooked recipe with the
alternatives), so both see a recipe the same way. Pure: the caller loads a UserContext first
(see load_user_context in weights.py).
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.models import DietaryRestriction, Feature, Recipe
from app.recipes.diet import leave_out, recipe_broken_restrictions
from app.recipes.pantry_match import Needed, PantryStock, match
from app.recipes.units import Unit, Weights
from app.recommendations.scoring import Ratings, RecipeItem, feature_values, item_buy_cost

NO_RATINGS = Ratings(average=None, count=0, mine=None)


@dataclass(frozen=True)
class UserContext:
    """Everything about the user (and today) that a recipe's feature values depend on."""

    stock: list[PantryStock]
    restrictions: set[DietaryRestriction]
    tag_weights: Mapping[str, float]
    # Ingredient id -> (price, unit), see get_ingredient_prices.
    prices: Mapping[uuid.UUID, tuple[Decimal, Unit]]
    today: date


def fits_diet(recipe: Recipe, restrictions: set[DietaryRestriction]) -> bool:
    return not recipe_broken_restrictions(
        ((ri.ingredient.contains, ri.optional) for ri in recipe.ingredients), restrictions
    )


def recipe_items(recipe: Recipe, ctx: UserContext) -> list[RecipeItem]:
    """The recipe's ingredients matched against the pantry and priced.

    Optional ingredients the user's diet rules out are left out, as on the recipe page.
    """
    items = []
    for ri in recipe.ingredients:
        if leave_out(ri.ingredient.contains, ri.optional, ctx.restrictions):
            continue
        unit = Unit(ri.unit) if ri.unit else None
        weights = Weights.of(ri.ingredient)
        m = match(Needed(ri.ingredient_id, ri.quantity, unit, ri.ingredient.is_staple, weights), ctx.stock, ctx.today)
        price, price_unit = ctx.prices.get(ri.ingredient_id, (None, None))
        cost = item_buy_cost(ri.quantity, unit, m, price, price_unit, weights)
        items.append(RecipeItem(ri.quantity, ri.optional, m, cost))
    return items


def recipe_values(
    recipe: Recipe, items: list[RecipeItem], ratings: Ratings, ctx: UserContext
) -> dict[Feature, float]:
    """The recipe's value (0 to 1) for every feature. `items`: from recipe_items.

    With no prices loaded at all, cost is 0 for every recipe: it would be made of guesses only, and
    the user's cost weight would be learned from them.
    """
    values = feature_values(items, [t.tag for t in recipe.tags], ratings, ctx.tag_weights, ctx.today)
    if not ctx.prices:
        values[Feature.COST] = 0.0
    return values
