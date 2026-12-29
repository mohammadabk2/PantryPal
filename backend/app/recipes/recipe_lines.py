"""What a user really needs to cook a recipe: its ingredients, adjusted to their diet.

- Optional ingredients their diet leaves out are dropped (diet.leave_out).
- Ingredients that break their diet are replaced by the substitute they picked, or by the first,
  best one if they didn't pick (swaps.py). One with no substitute, or that they chose to keep,
  stays as it is.
- If that puts the same ingredient in the recipe twice, the amounts are added up.

The shopping list and cooking both start from here, so they always agree with each other and
with the swaps the recipe page shows.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DietaryRestriction, Ingredient, Recipe
from app.recipes.diet import leave_out
from app.recipes.swaps import IngredientInfo, SwapOption, SwapPlan, suggest_swaps
from app.recipes.swaps import RecipeLine as SwapLine
from app.recipes.units import Unit, Weights


@dataclass(frozen=True)
class NeededLine:
    """An ingredient to use, for the recipe's own number of servings."""

    ingredient: Ingredient
    quantity: Decimal | None  # None: "to taste"
    unit: Unit | None
    optional: bool = False


@dataclass(frozen=True)
class RecipeSwapPlan:
    plan: SwapPlan
    by_slug: Mapping[str, Ingredient]  # every ingredient; empty when the user has no restrictions


def parse_choices(choose: Iterable[str] | None) -> dict[str, str]:
    """["egg:tofu"] -> {"egg": "tofu"}. Anything not written like that is ignored."""
    return dict(c.split(":", 1) for c in choose or [] if ":" in c)


def plan_swaps(
    db: Session, recipe: Recipe, restrictions: Iterable[DietaryRestriction], choices: Mapping[str, str] | None
) -> RecipeSwapPlan:
    """The swaps for a recipe, with the user's picks (original slug -> substitute slug)."""
    restrictions = frozenset(restrictions)
    if not restrictions:
        return RecipeSwapPlan(SwapPlan((), frozenset()), {})
    # Every ingredient, since any of them can be a substitute. Fine for hundreds of rows.
    by_slug = {i.slug: i for i in db.scalars(select(Ingredient))}
    infos = {
        slug: IngredientInfo(slug, frozenset(i.contains), Unit(i.default_unit)) for slug, i in by_slug.items()
    }
    lines = [
        SwapLine(
            ri.ingredient.slug,
            frozenset(ri.ingredient.contains),
            ri.quantity,
            Unit(ri.unit) if ri.unit else None,
            ri.optional,
            Weights.of(ri.ingredient),
        )
        for ri in recipe.ingredients
    ]
    return RecipeSwapPlan(suggest_swaps(lines, restrictions, infos, choices=choices), by_slug)


def needed_lines(
    db: Session,
    recipe: Recipe,
    restrictions: Iterable[DietaryRestriction],
    choices: Mapping[str, str] | None = None,
) -> list[NeededLine]:
    """The ingredients to shop for and cook with."""
    restrictions = frozenset(restrictions)
    swaps = plan_swaps(db, recipe, restrictions, choices)
    return merge_lines(apply_swaps(recipe, restrictions, swaps).values())


def apply_swaps(
    recipe: Recipe, restrictions: Iterable[DietaryRestriction], swaps: RecipeSwapPlan
) -> dict[uuid.UUID, NeededLine]:
    """The recipe's own ingredient id -> what to use for it. Left-out ingredients are absent."""
    result = {}
    for ri in recipe.ingredients:
        if leave_out(ri.ingredient.contains, ri.optional, restrictions):
            continue
        swap = swaps.plan.picked.get(ri.ingredient.slug)
        if swap is None:
            line = NeededLine(ri.ingredient, ri.quantity, Unit(ri.unit) if ri.unit else None, ri.optional)
        else:
            line = swap_line(swap, swaps, ri.optional)
        result[ri.ingredient_id] = line
    return result


def swap_line(swap: SwapOption, swaps: RecipeSwapPlan, optional: bool) -> NeededLine:
    return NeededLine(swaps.by_slug[swap.slug], swap.quantity, swap.unit, optional)


def merge_lines(lines: Iterable[NeededLine]) -> list[NeededLine]:
    """Add up lines of the same ingredient, in the first one's unit.

    Otherwise 100 g of tofu in the recipe and 150 g instead of eggs would each be checked
    against the same tofu in the pantry. Lines stay separate if their units can't be compared, or
    if only one of them is optional (optional ingredients aren't bought).
    """
    merged: list[NeededLine] = []
    for line in lines:
        for n, other in enumerate(merged):
            if other.ingredient.id != line.ingredient.id or other.optional != line.optional:
                continue
            if line.quantity is None or line.unit is None:
                break  # "to taste" adds nothing
            if other.quantity is None or other.unit is None:
                merged[n] = line
                break
            more = Weights.of(line.ingredient).convert(line.quantity, line.unit, other.unit)
            if more is not None:
                merged[n] = replace(other, quantity=other.quantity + more)
                break
        else:
            merged.append(line)
    return merged
