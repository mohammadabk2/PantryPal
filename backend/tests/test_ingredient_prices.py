"""Ingredient prices worked out from supermarket products (app/prices/ingredient_prices.py)."""

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.models import Ingredient, IngredientPrice, Price, Product
from app.prices.ingredient_prices import update_ingredient_prices
from app.prices.linker import find_ingredient, link_products
from app.prices.loader import load_prices


def ingredient(db, slug, unit, **fields) -> Ingredient:
    row = Ingredient(slug=slug, name={"en": slug}, default_unit=unit, **fields)
    db.add(row)
    db.flush()
    return row


def product(db, ing, price, quantity, unit, chain="shufersal"):
    row = Product(
        barcode=f"t{id(object())}{price}{quantity}{chain}", name="x", quantity=quantity and D(quantity), unit=unit,
        ingredient_id=ing.id, prices=[Price(chain=chain, price=D(price))],
    )
    db.add(row)
    db.flush()


def prices(db) -> dict[str, tuple[D, str]]:
    rows = db.execute(select(Ingredient.slug, IngredientPrice.price, IngredientPrice.unit).join(IngredientPrice))
    return {slug: (price, unit) for slug, price, unit in rows}


def test_median_price_per_kg_of_every_product(db):
    flour = ingredient(db, "t_flour", "g")
    product(db, flour, "5.00", "1", "kg")
    product(db, flour, "4.00", "500", "g", chain="rami_levy")  # 8.00 per kg
    product(db, flour, "90.00", "100", "g")  # an oddity: 900 per kg
    update_ingredient_prices(db)
    assert prices(db) == {"t_flour": (D("8.00"), "kg")}


def test_volume_is_per_litre_and_pieces_use_their_weight(db):
    milk, onion = ingredient(db, "t_milk", "ml"), ingredient(db, "t_onion", "pcs", piece_grams=D(150))
    product(db, milk, "3.50", "500", "ml")
    product(db, onion, "6.00", "1", "kg")  # 0.90 for a 150 g onion
    update_ingredient_prices(db)
    assert prices(db) == {"t_milk": (D("7.00"), "l"), "t_onion": (D("0.90"), "pcs")}


def test_no_usable_product_means_no_price(db):
    lamb, miso = ingredient(db, "t_lamb", "g"), ingredient(db, "t_miso", "g")
    ingredient(db, "t_salt", "g", is_staple=True)
    product(db, miso, "20.00", None, None)  # size unknown
    product(db, lamb, "20.00", "1", "pcs")  # we don't know what a piece weighs
    result = update_ingredient_prices(db)
    assert prices(db) == {}
    assert (result.priced, result.unpriced) == (0, ["t_lamb", "t_miso"])


def test_products_without_a_size_dont_stop_pricing(db):
    """From the bot's file to the prices: a product with no package size is saved but not used."""
    ingredient(db, "white_rice", "g")
    rice = {"ItemName": "אורז יסמין", "Source": "Shufersal"}
    load_prices(db, [{**rice, "ItemCode": "7290112345678", "ItemPrice": "3.00"}])
    link_products(db)
    assert update_ingredient_prices(db).unpriced == ["white_rice"]  # N/A, not 0
    assert prices(db) == {}

    sized = {**rice, "ItemCode": "7290112345679", "ItemPrice": "5.00", "PackageSize": "500", "PackageUnit": "g"}
    load_prices(db, [sized])
    link_products(db)
    update_ingredient_prices(db)
    assert prices(db) == {"white_rice": (D("10.00"), "kg")}  # only the one with a size
    sizes = {p.barcode: (p.quantity, p.unit) for p in db.scalars(select(Product))}
    assert sizes == {"7290112345678": (None, None), "7290112345679": (D(500), "g")}


def test_old_prices_are_replaced_or_removed(db):
    flour, rice = ingredient(db, "t_flour", "g"), ingredient(db, "t_rice", "g")
    db.add_all([IngredientPrice(ingredient_id=i.id, price=D(99), unit="kg") for i in (flour, rice)])
    product(db, flour, "5.00", "1", "kg")
    update_ingredient_prices(db)
    assert prices(db) == {"t_flour": (D("5.00"), "kg")}


def test_stock_powder_is_priced_as_the_stock_it_makes(db):
    ingredient(db, "chicken_stock", "ml")
    raw = {"ItemCode": "7290000000001234", "ItemName": "אבקת מרק בטעם עוף 400 גרם", "ItemPrice": "20.00",
           "Source": "Shufersal", "PackageSize": "400", "PackageUnit": "g"}
    raw["ItemCode"] = "7290112345678"
    load_prices(db, [raw])
    for _ in range(2):  # linking again must not multiply the size again
        link_products(db)
        update_ingredient_prices(db)
        assert prices(db) == {"chicken_stock": (D("1.00"), "l")}  # 400 g makes 20 l


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("חציל", "eggplant"),
        ("חציל במיונז 250 גרם", None),
        ("חציל בטחינה 400 גרם", None),
        ("אורז סושי 1 ק\"ג סוגת", "sushi_rice"),
        ("אורז יסמין 5 ק\"ג", "white_rice"),
        ("חומוס 1 ק\"ג סוגת", "dried_chickpeas"),
        ("חומוס אחלה 750 גר'", None),
        ("שקד בציפוי שוקולד לב", None),
        ("מלפפונים בחומץ 7-9 ר", "pickles"),
        ("בורקס פילו גבינה 600 גרם", None),
        ("בצק פילו 500 גרם", "phyllo_dough"),
        ("פסטה פוזילי ללא גלוטן400", "gluten_free_pasta"),
        ("פסטה פוזילי 500גר רמ", "short_pasta"),
        ("פירורי לחם לל\"ג300 שרהלה", None),
        ("טירמיסו 82 גרם", None),
    ],
)
def test_rules_for_the_newer_ingredients(name, slug):
    assert find_ingredient(name) == slug
