"""Puts the scraping bot's output into the products and prices tables.

The bot (utils/scraping_bot) writes a JSON list of items as the chains publish them:
    {"ItemCode": "7290000042435", "ItemName": "...", "ItemPrice": "7.10", "Source": "Shufersal",
     "Quantity": "1.00", "UnitQty": "ליטר", "UnitOfMeasure": "1ליטר"}

Loading again updates the prices. A product missing from a newer file keeps its last price;
Price.updated_at tells how old that is.
"""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Chain, Price, Product
from app.recipes.units import Unit

# The bot's Source -> chain. When both chains sell a product, its name and size come from the
# first one here: Shufersal's names are cut off less.
SOURCES = {"Shufersal": Chain.SHUFERSAL, "Rami Levi": Chain.RAMI_LEVY}

# UnitQty -> unit. Others (meters, unknown) leave the package size empty.
UNITS = {
    "גרם": Unit.G,
    "קילוגרם": Unit.KG,
    "מיליליטר": Unit.ML,
    "ליטר": Unit.L,
    "יחידות": Unit.PCS,
}

# Codes the chains give to their own items, mostly loose fruit and vegetables. They look like
# barcodes, but each chain uses them differently: 7290000000107 is a pepper in Shufersal and a
# zucchini in Rami Levy.
INTERNAL_PREFIX = "729000000"

MAX_PRICE = Decimal("99999999.99")  # what Numeric(10, 2) holds
MAX_QUANTITY = Decimal("9999999.999")  # what Numeric(10, 3) holds


@dataclass(frozen=True)
class Item:
    """One product in one chain, ready to save."""

    chain: Chain
    barcode: str
    name: str
    price: Decimal
    quantity: Decimal | None
    unit: Unit | None


@dataclass(frozen=True)
class LoadResult:
    loaded: Counter[Chain]  # prices saved, per chain
    skipped: int  # items without a usable code, name, price or source


def product_barcode(code: str, chain: Chain) -> str | None:
    """The Product.barcode for a chain's item code, or None if it isn't a code.

    Real barcodes are the same in every chain, so its prices can be compared. The files drop
    leading zeros; they are put back, since a scanner reads all 13 digits. A chain's own code
    gets the chain's name in front, so it never mixes with another chain's product.
    """
    if not (code.isascii() and code.isdigit()):
        return None
    code = code.lstrip("0")
    if not code or len(code) > 14:
        return None
    if len(code) < 8 or (len(code) == 13 and code.startswith(INTERNAL_PREFIX)):
        return f"{chain.value}:{code}"
    return code if len(code) == 8 else code.zfill(13)


def _positive(text: str, places: str, maximum: Decimal) -> Decimal | None:
    """The number rounded to `places`, or None if it isn't a number the column can hold."""
    try:
        number = Decimal(text)
        if not 0 < number <= maximum:  # raises for NaN
            return None
        return number.quantize(Decimal(places)) or None  # None if it rounds to 0
    except InvalidOperation:
        return None


def package_size(raw: dict[str, str]) -> tuple[Decimal, Unit] | tuple[None, None]:
    unit = UNITS.get(raw.get("UnitQty", ""))
    # Rami Levy writes liters as an unknown unit ("לא ידוע"), but prices the item per liter.
    if unit is None and raw.get("UnitOfMeasure") == "ליטר":
        unit = Unit.L
    quantity = _positive(raw.get("Quantity", ""), "0.001", MAX_QUANTITY)
    if unit is None or quantity is None:
        return None, None
    return quantity, unit


def parse_item(raw: dict[str, str]) -> Item | None:
    """None if the item can't be saved: unknown chain, or no usable code, name or price."""
    chain = SOURCES.get(raw.get("Source", ""))
    if chain is None:
        return None
    barcode = product_barcode(raw.get("ItemCode", ""), chain)
    name = " ".join(raw.get("ItemName", "").split())[:200]
    price = _positive(raw.get("ItemPrice", ""), "0.01", MAX_PRICE)
    if barcode is None or not name or price is None:
        return None
    quantity, unit = package_size(raw)
    return Item(chain, barcode, name, price, quantity, unit)


def load_prices(db: Session, raw_items: list[dict[str, str]]) -> LoadResult:
    """Add new products and set every item's price. Doesn't commit."""
    items: dict[tuple[Chain, str], Item] = {}  # a repeated item: the last one wins
    skipped = 0
    for raw in raw_items:
        item = parse_item(raw)
        if item is None:
            skipped += 1
        else:
            items[item.chain, item.barcode] = item
    if not items:
        return LoadResult(Counter(), skipped)

    # One row per barcode, from the first chain in SOURCES that has it.
    order = list(SOURCES.values())
    products: dict[str, Item] = {}
    for item in sorted(items.values(), key=lambda i: order.index(i.chain)):
        known = products.get(item.barcode)
        if known is None or (known.quantity is None and item.quantity is not None):
            products[item.barcode] = item

    # A known product stays as it is (it may have been corrected by hand), except that a missing
    # package size is filled in.
    new = insert(Product)
    db.execute(
        new.on_conflict_do_update(
            index_elements=[Product.barcode],
            set_={"quantity": new.excluded.quantity, "unit": new.excluded.unit, "updated_at": func.now()},
            where=Product.quantity.is_(None) & new.excluded.quantity.is_not(None),
        ),
        [
            {"barcode": i.barcode, "name": i.name, "quantity": i.quantity, "unit": i.unit}
            for i in products.values()
        ],
    )

    ids = {barcode: id_ for barcode, id_ in db.execute(select(Product.barcode, Product.id))}
    new = insert(Price)
    db.execute(
        new.on_conflict_do_update(
            constraint="uq_prices_product_id_chain",
            # updated_at moves even if the price is the same: it was seen again, so it's current.
            set_={"price": new.excluded.price, "updated_at": func.now()},
        ),
        [{"product_id": ids[i.barcode], "chain": i.chain, "price": i.price} for i in items.values()],
    )
    db.expire_all()  # products already in the session don't know about the new values
    return LoadResult(Counter(i.chain for i in items.values()), skipped)
