"""Compare a recipe's ingredients with what's in the user's pantry.

Only pantry items linked to an ingredient (PantryItem.ingredient_id) count. Several pantry
items of the same ingredient (e.g. two cartons of milk with different dates) are added up. Expired items
don't count; an item can still be used on its expiration date.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.recipes.units import NO_WEIGHTS, Unit, Weights


class Status(StrEnum):
    HAVE = "have"  # in the pantry, enough
    NOT_ENOUGH = "not_enough"  # in the pantry, but less than the recipe needs
    UNKNOWN = "unknown"  # in the pantry, but the amounts can't be compared
    MISSING = "missing"  # not in the pantry
    STAPLE = "staple"  # a basic (salt, oil, ...) we assume you have, even if the pantry has too little


@dataclass(frozen=True)
class PantryStock:
    ingredient_id: uuid.UUID
    quantity: Decimal
    unit: Unit
    expiration_date: date | None
    estimated: bool = False  # expiration_date is our guess (app/recipes/shelf_life.py)


@dataclass(frozen=True)
class Needed:
    ingredient_id: uuid.UUID
    quantity: Decimal | None  # None: "to taste", any amount will do
    unit: Unit | None
    is_staple: bool
    # The ingredient's weights, so grams in the pantry compare with a recipe's teaspoons or pieces.
    weights: Weights = NO_WEIGHTS


@dataclass(frozen=True)
class Match:
    status: Status
    # For NOT_ENOUGH: how much more to buy, in the recipe's unit.
    missing_quantity: Decimal | None = None
    # Soonest expiration date among the matching pantry items, if any.
    expires_on: date | None = None
    expires_on_estimated: bool = False


def match(needed: Needed, stock: list[PantryStock], today: date) -> Match:
    """How well the pantry covers one recipe ingredient. `stock` may hold any ingredients."""
    items = [
        s
        for s in stock
        if s.ingredient_id == needed.ingredient_id
        and (s.expiration_date is None or s.expiration_date >= today)
    ]
    if not items:
        return Match(Status.STAPLE if needed.is_staple else Status.MISSING)

    # On the same day, a date the user entered (estimated=False) comes before a guess.
    dates = [(s.expiration_date, s.estimated) for s in items if s.expiration_date is not None]
    expires_on, estimated = min(dates) if dates else (None, False)

    if needed.quantity is None or needed.unit is None:
        return Match(Status.HAVE, expires_on=expires_on, expires_on_estimated=estimated)

    # Add up everything we can express in the recipe's unit.
    converted = [needed.weights.convert(s.quantity, s.unit, needed.unit) for s in items]
    comparable = [q for q in converted if q is not None]
    have = sum(comparable, Decimal(0))
    if have >= needed.quantity:
        return Match(Status.HAVE, expires_on=expires_on, expires_on_estimated=estimated)
    if needed.is_staple:
        return Match(Status.STAPLE, expires_on=expires_on, expires_on_estimated=estimated)
    # Some items can't be compared (pantry has "500 g", the recipe wants "2 tbsp", and we don't
    # know what a teaspoon of it weighs), so there may or may not be enough.
    if len(comparable) < len(converted):
        return Match(Status.UNKNOWN, expires_on=expires_on, expires_on_estimated=estimated)
    return Match(
        Status.NOT_ENOUGH,
        missing_quantity=needed.quantity - have,
        expires_on=expires_on,
        expires_on_estimated=estimated,
    )
