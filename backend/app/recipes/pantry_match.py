"""Compare a recipe's ingredients with what's in the user's pantry.

Only pantry items linked to an ingredient (PantryItem.ingredient_id) count. Several pantry
items of the same ingredient (e.g. two cartons of milk with different dates) are added up.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.recipes.units import Unit, convert


class Status(StrEnum):
    HAVE = "have"  # in the pantry, enough (or the amounts can't be compared)
    NOT_ENOUGH = "not_enough"  # in the pantry, but less than the recipe needs
    MISSING = "missing"  # not in the pantry
    STAPLE = "staple"  # not in the pantry, but a basic (salt, oil, ...) we assume you have


@dataclass(frozen=True)
class PantryStock:
    ingredient_id: uuid.UUID
    quantity: Decimal
    unit: Unit
    expiration_date: date | None


@dataclass(frozen=True)
class Needed:
    ingredient_id: uuid.UUID
    quantity: Decimal | None  # None: "to taste", any amount will do
    unit: Unit | None
    is_staple: bool


@dataclass(frozen=True)
class Match:
    status: Status
    # For NOT_ENOUGH: how much more to buy, in the recipe's unit.
    missing_quantity: Decimal | None = None
    # Soonest expiration date among the matching pantry items, if any.
    expires_on: date | None = None


def match(needed: Needed, stock: list[PantryStock]) -> Match:
    """How well the pantry covers one recipe ingredient. `stock` may hold any ingredients."""
    items = [s for s in stock if s.ingredient_id == needed.ingredient_id]
    if not items:
        return Match(Status.STAPLE if needed.is_staple else Status.MISSING)

    dates = [s.expiration_date for s in items if s.expiration_date is not None]
    expires_on = min(dates) if dates else None

    if needed.quantity is None or needed.unit is None:
        return Match(Status.HAVE, expires_on=expires_on)

    # Add up everything we can express in the recipe's unit. If nothing can (pantry has
    # "500 g" and the recipe wants "2 tbsp"), we can't tell, so assume it's enough.
    converted = [convert(s.quantity, s.unit, needed.unit) for s in items]
    comparable = [q for q in converted if q is not None]
    if not comparable or len(comparable) < len(converted):
        return Match(Status.HAVE, expires_on=expires_on)

    have = sum(comparable, Decimal(0))
    if have >= needed.quantity:
        return Match(Status.HAVE, expires_on=expires_on)
    return Match(Status.NOT_ENOUGH, missing_quantity=needed.quantity - have, expires_on=expires_on)
