"""Loading the scraping bot's output into products and prices (app/prices/loader.py)."""

from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import func, select, update

from app.models import Chain, Price, Product
from app.prices.loader import load_prices, package_size, parse_item, product_barcode

MILK = "7290000042435"
LONG_AGO = datetime(2026, 1, 1, tzinfo=UTC)


def raw(code=MILK, price="7.10", source="Shufersal", name="חלב 1%", quantity="1.00", unit="ליטר", per="1ליטר"):
    return {
        "ItemCode": code,
        "ItemName": name,
        "ItemPrice": price,
        "Source": source,
        "Quantity": quantity,
        "UnitQty": unit,
        "UnitOfMeasure": per,
    }


def saved(db) -> dict[tuple[str, str], D]:
    rows = db.execute(select(Product.barcode, Price.chain, Price.price).join(Price.product))
    return {(barcode, chain): price for barcode, chain, price in rows}


# --- Reading one item (no database) ---


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (MILK, MILK),
        ("72940754", "72940754"),  # EAN-8
        ("16000423534", "0016000423534"),  # leading zeros the file dropped
        ("0016000423534", "0016000423534"),
        ("7290000000107", "rami_levy:7290000000107"),  # the chain's own code
        ("4011", "rami_levy:4011"),
        ("", None),
        ("000", None),
        ("12AB5678", None),
        ("1" * 15, None),
    ],
)
def test_barcode(code, expected):
    assert product_barcode(code, Chain.RAMI_LEVY) == expected


@pytest.mark.parametrize(
    ("quantity", "unit", "per", "expected"),
    [
        ("439.00", "גרם", "100 גרם", (D(439), "g")),
        ("1.43", "קילוגרם", "1קילוגרם", (D("1.43"), "kg")),
        ("1.32", "לא ידוע", "ליטר", (D("1.32"), "l")),  # Rami Levy's liters
        ("0.68", "לא ידוע", "100 מטרים", (None, None)),
        ("30.00", "מטרים", "מטרים", (None, None)),
        ("0.00", "ליטר", "1ליטר", (None, None)),
        ("0.0001", "ליטר", "1ליטר", (None, None)),  # rounds to 0
        ("", "גרם", "", (None, None)),
    ],
)
def test_package_size(quantity, unit, per, expected):
    assert package_size(raw(quantity=quantity, unit=unit, per=per)) == expected


@pytest.mark.parametrize(
    "bad",
    [
        {"price": "0.00"},
        {"price": "-1"},
        {"price": ""},
        {"price": "NaN"},
        {"price": "Infinity"},
        {"price": "0.001"},
        {"price": "999999999"},
        {"name": "  "},
        {"code": ""},
        {"source": "Other"},
    ],
)
def test_unusable_item(bad):
    assert parse_item(raw(**bad)) is None


def test_item_without_size_fields():
    """Files from before the bot kept the size."""
    item = parse_item({"ItemCode": MILK, "ItemName": "חלב", "ItemPrice": "7.1", "Source": "Rami Levi"})
    assert (item.chain, item.price, item.quantity, item.unit) == (Chain.RAMI_LEVY, D("7.10"), None, None)


# --- Saving ---


def test_same_barcode_in_both_chains_is_one_product(db):
    result = load_prices(
        db, [raw(source="Rami Levi", price="6.90", name="חלב תנ"), raw(price="7.10", name="חלב תנובה 1%")]
    )
    assert saved(db) == {(MILK, "rami_levy"): D("6.90"), (MILK, "shufersal"): D("7.10")}
    product = db.scalar(select(Product))
    assert (product.name, product.quantity, product.unit) == ("חלב תנובה 1%", D(1), "l")
    assert result.loaded == {Chain.RAMI_LEVY: 1, Chain.SHUFERSAL: 1}


def test_internal_code_is_a_product_per_chain(db):
    code = "7290000000107"
    load_prices(db, [raw(code, name="פלפל ירוק"), raw(code, name="קישוא", source="Rami Levi")])
    names = {barcode: name for barcode, name in db.execute(select(Product.barcode, Product.name))}
    assert names == {f"shufersal:{code}": "פלפל ירוק", f"rami_levy:{code}": "קישוא"}


def test_loading_again_updates_the_price(db):
    load_prices(db, [raw(price="7.10"), raw(price="6.90", source="Rami Levi")])
    db.execute(update(Price).values(updated_at=LONG_AGO))
    load_prices(db, [raw(price="7.50")])

    assert saved(db) == {(MILK, "shufersal"): D("7.50"), (MILK, "rami_levy"): D("6.90")}
    updated = {chain: at for chain, at in db.execute(select(Price.chain, Price.updated_at))}
    assert updated["shufersal"] > LONG_AGO
    assert updated["rami_levy"] == LONG_AGO  # not in the new file: kept, and visibly old


def test_unchanged_price_counts_as_fresh(db):
    load_prices(db, [raw()])
    db.execute(update(Price).values(updated_at=LONG_AGO))
    load_prices(db, [raw()])
    assert db.scalar(select(Price.updated_at)) > LONG_AGO


def test_known_product_is_not_overwritten(db):
    db.add(Product(barcode=MILK, name="Corrected", quantity=D(2), unit="l"))
    db.flush()
    load_prices(db, [raw()])
    product = db.scalar(select(Product))
    assert (product.name, product.quantity) == ("Corrected", D(2))


def test_missing_size_is_filled_in(db):
    load_prices(db, [raw(quantity="0.00")])
    load_prices(db, [raw(quantity="1.00", source="Rami Levi")])
    product = db.scalar(select(Product))
    assert (product.quantity, product.unit) == (D(1), "l")


def test_repeated_and_bad_items(db):
    result = load_prices(db, [raw(price="7.10"), raw(price="7.20"), raw(price="0"), {}])
    assert saved(db) == {(MILK, "shufersal"): D("7.20")}
    assert (result.loaded, result.skipped) == ({Chain.SHUFERSAL: 1}, 2)


def test_nothing_to_load(db):
    assert load_prices(db, []).loaded == {}
    assert db.scalar(select(func.count()).select_from(Product)) == 0
