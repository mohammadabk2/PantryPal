"""The products and prices tables against the real (test) database: adding, updating, constraints.

Each test runs in a transaction that is rolled back, so nothing is saved.
"""

from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.models import Chain, Ingredient, Price, Product

MILK = "7290000000001"
LONG_AGO = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def milk(db):
    """1 l of milk: 6.20 in Rami Levy, 6.90 in Shufersal, both last updated long ago."""
    product = Product(barcode=MILK, name="חלב 3%", quantity=D(1), unit="l")
    product.prices = [
        Price(chain=Chain.RAMI_LEVY, price=D("6.20"), updated_at=LONG_AGO),
        Price(chain=Chain.SHUFERSAL, price=D("6.90"), updated_at=LONG_AGO),
    ]
    db.add(product)
    db.flush()
    db.expire_all()  # the tests read what the database saved, not what we set here
    return product


def prices(db, product) -> dict[str, D]:
    rows = db.execute(select(Price.chain, Price.price).where(Price.product_id == product.id))
    return {chain: price for chain, price in rows}


def assert_rejected(db, row, constraint: str) -> None:
    db.add(row)
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert error.value.orig.diag.constraint_name == constraint


# --- Adding ---


def test_product_with_a_price_in_each_chain(db, milk):
    product = db.scalar(select(Product).where(Product.barcode == MILK))
    assert product.name == "חלב 3%"
    assert {p.chain: p.price for p in product.prices} == {"rami_levy": D("6.20"), "shufersal": D("6.90")}
    assert all(p.product is product for p in product.prices)


def test_size_and_ingredient_are_optional(db):
    product = Product(barcode="0012345", name="במבה")
    db.add(product)
    db.flush()
    db.expire_all()
    assert product.barcode == "0012345"  # leading zeros are kept
    assert (product.quantity, product.unit, product.ingredient, product.prices) == (None, None, None, [])


def test_cheapest_chain_first(db, milk):
    chains = db.scalars(
        select(Price.chain).join(Price.product).where(Product.barcode == MILK).order_by(Price.price)
    ).all()
    assert chains == [Chain.RAMI_LEVY, Chain.SHUFERSAL]


# --- Updating a price ---


def test_update_changes_only_that_chain(db, milk):
    price = db.scalar(select(Price).where(Price.product_id == milk.id, Price.chain == Chain.RAMI_LEVY))
    price.price = D("5.90")
    db.flush()
    db.expire_all()

    assert prices(db, milk) == {"rami_levy": D("5.90"), "shufersal": D("6.90")}
    assert price.updated_at > LONG_AGO
    other = db.scalar(select(Price).where(Price.product_id == milk.id, Price.chain == Chain.SHUFERSAL))
    assert other.updated_at == LONG_AGO


def test_upsert_replaces_the_price_instead_of_adding_a_row(db, milk):
    """How a price loader can write: insert, or update the row if the chain already has a price."""
    statement = insert(Price).values(product_id=milk.id, chain=Chain.SHUFERSAL, price=D("7.10"))
    db.execute(
        statement.on_conflict_do_update(
            constraint="uq_prices_product_id_chain",
            set_={"price": statement.excluded.price, "updated_at": func.now()},
        )
    )
    db.expire_all()

    assert prices(db, milk) == {"rami_levy": D("6.20"), "shufersal": D("7.10")}
    updated_at = db.scalar(
        select(Price.updated_at).where(Price.product_id == milk.id, Price.chain == Chain.SHUFERSAL)
    )
    assert updated_at > LONG_AGO


# --- What the database refuses ---


def test_barcode_is_unique(db, milk):
    assert_rejected(db, Product(barcode=MILK, name="Other"), "products_barcode_key")


def test_one_price_per_product_and_chain(db, milk):
    duplicate = Price(product_id=milk.id, chain=Chain.RAMI_LEVY, price=D("5.00"))
    assert_rejected(db, duplicate, "uq_prices_product_id_chain")


def test_same_chain_can_price_other_products(db, milk):
    bread = Product(barcode="7290000000002", name="לחם", prices=[Price(chain=Chain.RAMI_LEVY, price=D("8.50"))])
    db.add(bread)
    db.flush()
    assert prices(db, bread) == {"rami_levy": D("8.50")}


@pytest.mark.parametrize("amount", ["0", "-1"])
def test_price_must_be_positive(db, amount):
    product = Product(barcode=MILK, name="חלב", prices=[Price(chain=Chain.SHUFERSAL, price=D(amount))])
    assert_rejected(db, product, "ck_prices_price_positive")


@pytest.mark.parametrize(
    ("size", "constraint"),
    [
        ({"quantity": D(0), "unit": "l"}, "ck_products_quantity_positive"),
        ({"quantity": D(1)}, "ck_products_quantity_unit_together"),
        ({"unit": "l"}, "ck_products_quantity_unit_together"),
    ],
)
def test_bad_package_size(db, size, constraint):
    assert_rejected(db, Product(barcode=MILK, name="חלב", **size), constraint)


# --- Deleting ---


def test_deleting_a_product_deletes_its_prices(db, milk):
    db.delete(milk)
    db.flush()
    assert db.scalar(select(func.count()).select_from(Price)) == 0


def test_deleting_an_ingredient_keeps_the_product(db, milk):
    ingredient = Ingredient(slug="test_milk", name={"en": "Milk"}, default_unit="ml")
    milk.ingredient = ingredient
    db.flush()
    db.delete(ingredient)
    db.flush()
    db.expire_all()

    assert milk.ingredient_id is None
    assert len(milk.prices) == 2
