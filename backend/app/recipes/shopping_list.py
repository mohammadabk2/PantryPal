"""Shopping list logic: what a recipe still needs, and merging lines of the same item.

What's missing is worked out by pantry_match, the same check the recipe page shows, so the
list never disagrees with it. Quantities are compared through units.py.

No database here: the router loads the pantry and the list, and saves the result.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from app.recipes.pantry_match import Needed, PantryStock, Status, match
from app.recipes.units import NO_WEIGHTS, Unit, Weights

# Numeric(10, 3), like pantry_items.quantity.
_STEP = Decimal("0.001")


@dataclass(frozen=True)
class RecipeLine:
    """One recipe ingredient, for the recipe's own number of servings."""

    ingredient_id: uuid.UUID
    quantity: Decimal | None  # None: "to taste"
    unit: Unit | None
    optional: bool
    is_staple: bool
    weights: Weights = NO_WEIGHTS  # the ingredient's, see units.Weights


@dataclass(frozen=True)
class ToBuy:
    """How much of an ingredient to buy. quantity None: any amount (a "to taste" ingredient)."""

    ingredient_id: uuid.UUID
    quantity: Decimal | None
    unit: Unit | None


@dataclass(frozen=True)
class ListLine:
    """A line already on the shopping list, not bought yet."""

    id: uuid.UUID
    ingredient_id: uuid.UUID | None
    name: str
    quantity: Decimal | None
    unit: Unit | None


@dataclass(frozen=True)
class Merge:
    """Put the new item into line `line_id`, which then has this quantity and unit."""

    line_id: uuid.UUID
    quantity: Decimal | None
    unit: Unit | None


def scale(quantity: Decimal, servings: int, recipe_servings: int) -> Decimal:
    """A recipe amount for `servings` instead of the recipe's own servings."""
    return quantity * servings / recipe_servings


def missing_ingredients(
    lines: list[RecipeLine],
    stock: list[PantryStock],
    servings: int,
    recipe_servings: int,
    today: date,
) -> list[ToBuy]:
    """What to buy to cook `servings` servings with what's in the pantry.

    - Missing: the whole amount. Not enough: only what's missing.
    - Rounded up: pieces to whole ones (half a pepper means buying one), others to 0.001.
    - Skipped: optional ingredients and staples (salt, oil, ...), which never count as missing,
      and amounts that can't be compared (pantry has "1 pcs", recipe wants "200 g"): the user
      has some, and we can't tell if it's enough.
    """
    if servings < 1 or recipe_servings < 1:
        raise ValueError("servings must be at least 1")

    to_buy = []
    for line in lines:
        if line.optional:
            continue
        quantity = None if line.quantity is None else scale(line.quantity, servings, recipe_servings)
        m = match(Needed(line.ingredient_id, quantity, line.unit, line.is_staple, line.weights), stock, today)
        if m.status == Status.MISSING:
            to_buy.append(ToBuy(line.ingredient_id, _round_up(quantity, line.unit), line.unit))
        elif m.status == Status.NOT_ENOUGH:
            to_buy.append(ToBuy(line.ingredient_id, _round_up(m.missing_quantity, line.unit), line.unit))
    return to_buy


def find_merge(
    lines: list[ListLine],
    ingredient_id: uuid.UUID | None,
    name: str,
    quantity: Decimal | None,
    unit: Unit | None,
    weights: Weights = NO_WEIGHTS,
) -> Merge | None:
    """The line a new item should be merged into, or None to add it as a new line.

    The same item is the same ingredient, or for items with no ingredient, the same name in any
    case. Amounts are added up in the line's unit. If the units can't be compared (a line in
    "pcs", the new item in "g", and `weights`, the ingredient's, don't say what a piece weighs)
    they stay separate lines.
    """
    for line in lines:
        if ingredient_id is not None:
            same = line.ingredient_id == ingredient_id
        else:
            same = line.ingredient_id is None and line.name.strip().casefold() == name.strip().casefold()
        if not same:
            continue
        if quantity is None or unit is None:
            return Merge(line.id, line.quantity, line.unit)  # "any amount" adds nothing
        if line.quantity is None or line.unit is None:
            return Merge(line.id, quantity, unit)  # the line now gets an amount
        # Weights only apply to the same ingredient; items matched by name have none.
        converted = (weights if ingredient_id is not None else NO_WEIGHTS).convert(quantity, unit, line.unit)
        if converted is None:
            continue
        return Merge(line.id, (line.quantity + converted).quantize(_STEP, rounding=ROUND_HALF_UP), line.unit)
    return None


def _round_up(quantity: Decimal | None, unit: Unit | None) -> Decimal | None:
    """Rounded up, since it's better to buy a little more than too little: pieces to whole ones
    (shops don't sell half a pepper), other units to the database's precision."""
    if quantity is None:
        return None
    step = Decimal(1) if unit == Unit.PCS else _STEP
    return quantity.quantize(step, rounding=ROUND_CEILING).quantize(_STEP)
