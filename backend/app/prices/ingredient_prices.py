"""Each ingredient's price, worked out from what its linked products cost in the supermarkets.

The price of 1 kg, 1 l or 1 piece is the median over every linked product in every chain. The
median, because a few products are always unusual: organic, tiny packs, or a wrong size in the
chain's file.

There are no made-up prices: an ingredient with no usable product gets no row, and the app shows
the price as not available.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from statistics import median

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Ingredient, IngredientPrice, Price, Product
from app.recipes.units import Unit, UnitKind, Weights, unit_kind

SOURCE = "supermarkets"

_PRICE_UNITS = {UnitKind.MASS: Unit.KG, UnitKind.VOLUME: Unit.L, UnitKind.COUNT: Unit.PCS}
_CENT = Decimal("0.01")


@dataclass(frozen=True)
class PricingResult:
    priced: int
    unpriced: list[str]  # slugs with no price, sorted; staples left out, as they're never bought


def price_unit(ingredient: Ingredient) -> Unit:
    """What the price is for one of: kg, l or pcs, whichever fits how the ingredient is counted."""
    return _PRICE_UNITS[unit_kind(Unit(ingredient.default_unit))]


def update_ingredient_prices(db: Session) -> PricingResult:
    """Replace every ingredient's price with today's. Run after link_products. Doesn't commit."""
    ingredients = {i.id: i for i in db.scalars(select(Ingredient))}
    unit_prices: dict[uuid.UUID, list[Decimal]] = defaultdict(list)
    seen: dict[uuid.UUID, datetime] = {}
    rows = db.execute(
        select(Product.ingredient_id, Product.quantity, Product.unit, Price.price, Price.updated_at)
        .join(Price.product)
        .where(Product.ingredient_id.is_not(None), Product.quantity.is_not(None))
    )
    for ingredient_id, quantity, unit, price, updated_at in rows:
        ingredient = ingredients[ingredient_id]
        size = Weights.of(ingredient).convert(quantity, Unit(unit), price_unit(ingredient))
        if not size:
            continue  # e.g. sold by the piece, and we don't know what a piece weighs
        unit_prices[ingredient_id].append(price / size)
        seen[ingredient_id] = max(updated_at, seen.get(ingredient_id, updated_at))

    db.execute(delete(IngredientPrice))
    for ingredient_id, prices in unit_prices.items():
        db.add(
            IngredientPrice(
                ingredient_id=ingredient_id,
                price=max(Decimal(median(prices)).quantize(_CENT), _CENT),
                unit=price_unit(ingredients[ingredient_id]).value,
                source=SOURCE,
                updated_at=seen[ingredient_id],
            )
        )
    db.flush()
    unpriced = sorted(i.slug for i in ingredients.values() if i.id not in unit_prices and not i.is_staple)
    return PricingResult(len(unit_prices), unpriced)
