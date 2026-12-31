"""What cooking a recipe takes out of the user's pantry ("I made this recipe").

FEFO (First Expired, First Out): each ingredient is taken from the pantry item that
expires soonest, so food is used before it goes bad. This is PantryPal's main goal:
less food thrown away.

Same rules as pantry_match:
- Only pantry items linked to an ingredient count (the router passes the logged-in
  user's linked items only).
- Expired items are never used. An item can still be used on its expiration date.
- Quantities in different units are compared through units.py (250 g out of 1 kg), and
  across kinds with the ingredient's weights (1 tsp of cumin out of a 50 g jar).

What the pantry is short of is not an error: cooking takes what there is, and the
result says what couldn't be taken, so it can be shown or added to a shopping list.

No database here: the router loads the items and saves the changes.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.recipes.units import NO_WEIGHTS, Unit, Weights

# pantry_items.quantity is Numeric(10, 3).
_STEP = Decimal("0.001")
_ZERO = Decimal(0)


@dataclass(frozen=True)
class PantryLot:
    """One pantry item of the logged-in user."""

    id: uuid.UUID
    ingredient_id: uuid.UUID
    quantity: Decimal
    unit: Unit
    expiration_date: date | None


@dataclass(frozen=True)
class Used:
    """One recipe ingredient, for the recipe's own number of servings."""

    ingredient_id: uuid.UUID
    quantity: Decimal | None  # None: "to taste", nothing to take
    unit: Unit | None
    # The ingredient's weights, so teaspoons or pieces can be taken from an item kept in grams.
    weights: Weights = NO_WEIGHTS


@dataclass(frozen=True)
class NotTaken:
    """Part of an ingredient the pantry couldn't give, in the recipe's unit."""

    ingredient_id: uuid.UUID
    quantity: Decimal
    unit: Unit


@dataclass(frozen=True)
class PantryChanges:
    updated: dict[uuid.UUID, Decimal]  # pantry item id -> its new quantity (always > 0)
    removed: set[uuid.UUID]  # pantry items that ran out
    # Missing from the pantry, not enough of it, or in units we can't compare.
    not_taken: list[NotTaken] = field(default_factory=list)


def scale(quantity: Decimal, servings: int, recipe_servings: int) -> Decimal:
    """A recipe amount for `servings` instead of the recipe's own servings."""
    return quantity * servings / recipe_servings


def is_usable(lot: PantryLot, today: date) -> bool:
    """Not expired. An item can still be used on its expiration date."""
    return lot.expiration_date is None or lot.expiration_date >= today


def fefo_order(lots: list[PantryLot]) -> list[PantryLot]:
    """First Expired, First Out: soonest expiration first, items without a date last."""
    return sorted(lots, key=lambda lot: (lot.expiration_date is None, lot.expiration_date or date.max))


def cook(
    ingredients: list[Used],
    lots: list[PantryLot],
    servings: int,
    recipe_servings: int,
    today: date,
) -> PantryChanges:
    """The pantry changes for cooking `servings` servings. `lots` may hold any ingredients."""
    if servings < 1 or recipe_servings < 1:
        raise ValueError("servings must be at least 1")

    left = {lot.id: lot.quantity for lot in lots}  # what each item still has, as we go
    not_taken: list[NotTaken] = []

    for used in ingredients:
        if used.quantity is None or used.unit is None:
            continue  # "to taste"
        needed = scale(used.quantity, servings, recipe_servings)  # in used.unit

        usable = [lot for lot in lots if lot.ingredient_id == used.ingredient_id and is_usable(lot, today)]
        for lot in fefo_order(usable):
            if needed <= 0:
                break
            have = used.weights.convert(left[lot.id], lot.unit, used.unit)
            if have is None or have <= 0:
                continue  # can't compare (grams vs pieces, weight unknown), or already used up
            take = min(have, needed)  # never more than the item has
            needed -= take
            # Back to the item's unit. Converting there and back can leave a tiny negative
            # rest (e.g. through tsp = 5 ml), so stop at zero.
            taken = used.weights.convert(take, used.unit, lot.unit)
            assert taken is not None  # converts back, since it converted the other way above
            left[lot.id] = max(left[lot.id] - taken, _ZERO)

        if needed > 0:
            not_taken.append(NotTaken(used.ingredient_id, needed, used.unit))

    updated: dict[uuid.UUID, Decimal] = {}
    removed: set[uuid.UUID] = set()
    for lot in lots:
        if left[lot.id] == lot.quantity:
            continue  # untouched
        rest = left[lot.id].quantize(_STEP, rounding=ROUND_HALF_UP)
        # The database only allows quantity > 0, so an item that ran out is removed.
        if rest <= 0:
            removed.add(lot.id)
        else:
            updated[lot.id] = rest
    return PantryChanges(updated, removed, not_taken)
