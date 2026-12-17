"""The units a quantity can be in, and converting between them.

Pantry items and recipe ingredients both use these, so their quantities can be compared
(e.g. a recipe needs 4 eggs and the pantry has 2). Units of the same kind convert to
each other; different kinds can't be compared, except by the weight of one piece or one
teaspoon of the ingredient, where that is known.
"""

from decimal import Decimal
from enum import StrEnum


class Unit(StrEnum):
    """Allowed values for the unit columns. Checked in code, not by the database.

    The client shows these through translation keys (units.<value>), so add a translation
    in every client language when you add one.
    """

    G = "g"
    KG = "kg"
    ML = "ml"
    L = "l"
    TSP = "tsp"
    TBSP = "tbsp"
    CUP = "cup"
    PCS = "pcs"


class UnitKind(StrEnum):
    MASS = "mass"  # base unit: g
    VOLUME = "volume"  # base unit: ml
    COUNT = "count"  # base unit: pcs


# Unit -> (kind, how many base units one of it is).
_UNITS: dict[Unit, tuple[UnitKind, Decimal]] = {
    Unit.G: (UnitKind.MASS, Decimal(1)),
    Unit.KG: (UnitKind.MASS, Decimal(1000)),
    Unit.ML: (UnitKind.VOLUME, Decimal(1)),
    Unit.L: (UnitKind.VOLUME, Decimal(1000)),
    Unit.TSP: (UnitKind.VOLUME, Decimal(5)),
    Unit.TBSP: (UnitKind.VOLUME, Decimal(15)),
    Unit.CUP: (UnitKind.VOLUME, Decimal(240)),
    Unit.PCS: (UnitKind.COUNT, Decimal(1)),
}


def unit_kind(unit: Unit) -> UnitKind:
    return _UNITS[unit][0]


def to_base(quantity: Decimal, unit: Unit) -> tuple[Decimal, UnitKind]:
    """Quantity in its kind's base unit, e.g. (2, kg) -> (2000, mass)."""
    kind, factor = _UNITS[unit]
    return quantity * factor, kind


def convert(
    quantity: Decimal,
    from_unit: Unit,
    to_unit: Unit,
    piece_grams: Decimal | None = None,
    *,
    tsp_grams: Decimal | None = None,
) -> Decimal | None:
    """Quantity in another unit, or None if the two units are different kinds.

    An ingredient's weights (Ingredient.piece_grams and tsp_grams) let pieces and volumes convert to
    weight and back, approximately: 1 kg of onions at 150 g each is 6.67 pcs, and 1 tbsp of honey at
    7 g a teaspoon is 21 g.
    """
    base, kind = to_base(quantity, from_unit)
    to_kind, to_factor = _UNITS[to_unit]
    if kind == to_kind:
        return base / to_factor
    # What one base unit of each kind weighs, in grams.
    grams = {
        UnitKind.MASS: Decimal(1),
        UnitKind.COUNT: piece_grams,
        UnitKind.VOLUME: None if tsp_grams is None else tsp_grams / _UNITS[Unit.TSP][1],
    }
    weight, to_weight = grams[kind], grams[to_kind]
    if weight is None or to_weight is None:
        return None
    return base * weight / to_weight / to_factor
