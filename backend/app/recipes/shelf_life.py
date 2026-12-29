"""Estimating when fresh food with no printed date (vegetables, eggs, meat, ...) is gone.

Two guesses, from the ingredient's typical numbers (Ingredient.shelf_life_days and weekly_use):

- spoils_on: the last day it's probably still good.
- clear_by: the day it's probably gone, whether spoiled or used up, whichever comes first.

After clear_by the item is tagged "expired" or "finished", and waits for the user: they confirm
(the item is deleted) or keep it longer. Nothing is ever removed on a guess alone. Estimates
are not food-safety advice, and an expiration date the user entered always wins over them.

No database here: the routers load and save the items.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal
from enum import StrEnum
from typing import Protocol

from app.recipes.units import Unit, Weights

# Don't ask whether something is finished sooner than this, however little was bought.
MIN_USE_DAYS = 3


class Review(StrEnum):
    """Why an item past its clear_by date is probably gone. Labels in the client: pantry.review.*"""

    EXPIRED = "expired"
    FINISHED = "finished"


class _Perishable(Protocol):
    default_unit: str
    piece_grams: Decimal | None
    tsp_grams: Decimal | None
    shelf_life_days: int | None
    weekly_use: Decimal | None


@dataclass(frozen=True)
class Estimate:
    spoils_on: date
    clear_by: date


def spoils_on(ingredient: _Perishable | None, bought: date) -> date | None:
    """None if the item isn't linked to an ingredient, or the ingredient keeps for long."""
    if ingredient is None or ingredient.shelf_life_days is None:
        return None
    return bought + timedelta(days=ingredient.shelf_life_days)


def clear_by(ingredient: _Perishable, quantity: Decimal, unit: Unit, today: date, spoils: date) -> date:
    """The day `quantity` is used up at the normal pace starting `today`, but no later than `spoils`."""
    if ingredient.weekly_use is None:
        return spoils
    amount = Weights.of(ingredient).convert(quantity, unit, Unit(ingredient.default_unit))
    if amount is None:
        return spoils  # e.g. pieces of something we only know in grams
    # Compared as a number first: a huge quantity would overflow a date.
    days = max(MIN_USE_DAYS, int((amount * 7 / ingredient.weekly_use).to_integral_value(ROUND_CEILING)))
    return spoils if days >= (spoils - today).days else today + timedelta(days=days)


def estimate(ingredient: _Perishable | None, quantity: Decimal, unit: Unit, today: date) -> Estimate | None:
    """The estimate for an item bought today."""
    spoils = spoils_on(ingredient, today)
    if ingredient is None or spoils is None:
        return None
    return Estimate(spoils, clear_by(ingredient, quantity, unit, today, spoils))


def review(spoils: date | None, clear: date | None, today: date) -> Review | None:
    """The tag of an item with these estimates. None while it's probably still there."""
    if spoils is None or clear is None or clear >= today:
        return None
    return Review.FINISHED if clear < spoils else Review.EXPIRED
