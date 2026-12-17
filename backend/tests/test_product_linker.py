"""Linking products to ingredients by name (app/prices/linker.py). Names are from real price files."""

import json
from decimal import Decimal as D
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Ingredient, Product
from app.prices.linker import RULES_FILE, find_ingredient, link_products, normalize, package_contents

SEED = Path(__file__).resolve().parent.parent / "app" / "seed" / "data" / "ingredients.json"


@pytest.mark.parametrize(
    ("name", "ingredient"),
    [
        ("חלב טרי מהגולן 3% 1 ליטר", "milk"),
        ("שמן זית כתית750מ BORGES", "olive_oil"),  # number stuck to the word
        ('תפו"א לבן ארוז גורמה', "potato"),
        ("צ'דר פרוס 350גר", "cheddar"),
        ("שוק.מריר לינדט 70% 100ג", "dark_chocolate"),
        ("12 ביצי משק טריות L לסר", "egg"),  # starts with a number
        ("אגוזי *מלך קלופים 25", "walnuts"),
        # The more specific ingredient wins.
        ("בצל יבש", "onion"),
        ("בצל יבש אדום", "red_onion"),
        ("בצל ירוק רמי לוי", "green_onion"),
        ("רוטב סויה קלאסי אסם 290מ", "soy_sauce"),
        ("רוטב סויה תמרי אורגני592", "tamari"),
        ("ספגטי 500גר רמי לוי", "spaghetti"),
        ('ספגטי לל"ג 400ג ברילה', "gluten_free_pasta"),
        ("משקה סויה 1 ליטר vit", "soy_milk"),
        ("פטה כבשים 250 גרם", "feta"),
        ("פטה שקדים טבעי 200 גרם", "plant_cheese"),
        ("עגבניות שרי תמר", "cherry_tomatoes"),
        ("עגבניות מרוסקות 800 גרם", "canned_tomatoes"),
        # Canned or dry is only told by the size.
        ("שעועית שחורה 380גר ט", "canned_black_beans"),
        ("שעועית שחורה 500 גרם", None),
    ],
)
def test_finds_the_ingredient(name, ingredient):
    assert find_ingredient(name) == ingredient


@pytest.mark.parametrize(
    "name",
    [
        "עוגת שמרים קינמון 60",
        "גאודה כמון 30% משקל",
        "חלב מרוכז ממותק 370 גרם",
        "חלב עיזים4%שומן 1ל תנובה",
        "סוכריות גומי בננה 180 גר",
        "סוכר חום 1 ק\"ג פרימי",
        "עדשים M&M שוקולד 150 גרם",
        "בשר טחון ביונד מיט 2",
        "פרגית ממולא אורז פטריות",
        "מלפפונים בחומץ 7-9 ר",
        "שמן גוף בייבי כיף 50",
        "ביצי קינדר סופרייז20*3ג",
        "בצל קצוץ מוקפא 600 גרם",
        "יוגורט ביו קיווי 3%",
        "פילה סלמון מעושן פרוס100",
        "קרם ידים אפקטיב קר ע",
        "",
        "500",
    ],
)
def test_other_products_have_no_ingredient(name):
    assert find_ingredient(name) is None


def test_normalize():
    assert normalize('תפו"א בשקית 1.5ק"ג, MIX') == " תפוא בשקית 1 5 קג mix "
    assert normalize("קצוץ") == " קצוצ "  # no final letters


def test_rules_use_seeded_ingredients_once():
    slugs = [rule["ingredient"] for rule in json.loads(RULES_FILE.read_text(encoding="utf-8"))]
    seeded = {ingredient["slug"] for ingredient in json.loads(SEED.read_text(encoding="utf-8"))}
    assert set(slugs) <= seeded
    assert len(slugs) == len(set(slugs))


def test_ingredients_counted_in_recipes_have_a_piece_weight():
    """Without it, a vegetable sold by weight has no price in a recipe that says "2 onions"."""
    recipes = json.loads((SEED.parent / "recipes.json").read_text(encoding="utf-8"))
    counted = {i["slug"] for recipe in recipes for i in recipe["ingredients"] if i.get("unit") == "pcs"}
    weighed = {i["slug"] for i in json.loads(SEED.read_text(encoding="utf-8")) if "piece_grams" in i}
    assert counted - weighed == {"egg"}  # only sold by count


def test_spoon_measured_ingredients_sold_by_weight_have_a_teaspoon_weight():
    recipes = json.loads((SEED.parent / "recipes.json").read_text(encoding="utf-8"))
    spooned = {
        i["slug"] for r in recipes for i in r["ingredients"] if i.get("unit") in ("tsp", "tbsp", "cup")
    }
    by_weight = {
        i["slug"]
        for i in json.loads(SEED.read_text(encoding="utf-8"))
        if i["default_unit"] == "g" and not i.get("is_staple") and "tsp_grams" not in i
    }
    assert not spooned & by_weight


# --- Package size ---


@pytest.mark.parametrize(
    ("name", "quantity", "unit", "pack_grams", "expected"),
    [
        ("ביצים 12 יח גדול L", 1, "pcs", None, (12, "pcs")),
        ("ביצי חופש 12יח M", 1, "pcs", None, (12, "pcs")),
        ("30ביצי אומגה3 שופרסל", 1, "pcs", None, (30, "pcs")),
        ("מארז 11 פיתות רמי לו", 1, "pcs", None, (11, "pcs")),
        ("ביצים 12 יח גדול L", 12, "pcs", None, (12, "pcs")),  # already fixed
        ("בצל ירוק רמי לוי", 1, "pcs", D(100), (100, "g")),  # a bunch
        ("בזיליקום 50 גרם (ק)", 1, "pcs", D(80), (50, "g")),  # the name knows better
        ('שום ארוז קלוף 1 ק"ג', 1, "pcs", D(50), (1, "kg")),
        ('אורז יסמין 5 ק"ג', 5, "pcs", None, (5, "kg")),
        ("עדשים ירוקות 800 ג'", 10, "pcs", None, (800, "g")),
        ("אבקת אפיה מיימונס 10", 10, "pcs", None, (10, "pcs")),
        ("פטריות שמפניון ארוז", 1, "pcs", None, (None, None)),  # a pack of unknown size
        ("מארז 4*100 גרם", 1, "pcs", None, (None, None)),
        ("עגבניה", 1, "kg", D(50), (1, "kg")),  # other units are right already
        ("במבה", None, None, D(50), (None, None)),
    ],
)
def test_package_contents(name, quantity, unit, pack_grams, expected):
    size = None if quantity is None else D(quantity)
    assert package_contents(name, size, unit, pack_grams) == expected


# --- In the database ---


def add_product(db, barcode, name, **fields) -> Product:
    product = Product(barcode=barcode, name=name, **fields)
    db.add(product)
    db.flush()
    return product


@pytest.fixture
def milk(db):
    ingredient = Ingredient(slug="milk", name={"en": "Milk"}, default_unit="ml")
    db.add(ingredient)
    db.flush()
    return ingredient


def linked(db) -> dict[str, str | None]:
    rows = db.execute(select(Product.name, Ingredient.slug).outerjoin(Product.ingredient))
    return {name: slug for name, slug in rows}


def test_link_products(db, milk):
    add_product(db, "1", "חלב טרי 3%", quantity=D(1), unit="l")
    add_product(db, "2", "במבה")
    result = link_products(db)
    assert linked(db) == {"חלב טרי 3%": "milk", "במבה": None}
    assert (result.linked, result.total) == (1, 2)
    assert link_products(db) == result  # again: same links


def test_link_fixes_the_size(db):
    db.add_all(
        Ingredient(slug=slug, name={"en": slug}, default_unit="pcs") for slug in ("egg", "green_onion")
    )
    eggs = add_product(db, "1", "ביצים 12 יח גדול L", quantity=D(1), unit="pcs")
    onions = add_product(db, "2", "בצל ירוק", quantity=D(1), unit="pcs")
    other = add_product(db, "3", "מארז 3 מברשות שיניים", quantity=D(1), unit="pcs")
    for _ in range(2):  # the second run changes nothing
        link_products(db)
        for product in (eggs, onions, other):
            db.refresh(product)
        assert (eggs.quantity, eggs.unit) == (12, "pcs")
        assert (onions.quantity, onions.unit) == (100, "g")
        assert (other.quantity, other.unit) == (1, "pcs")  # not an ingredient: left alone


def test_wrong_link_is_removed(db, milk):
    """What happens to a product that an older version of the rules got wrong."""
    product = add_product(db, "1", "חלב מרוכז ממותק 370 גרם", ingredient_id=milk.id)
    link_products(db)
    db.refresh(product)
    assert product.ingredient_id is None


def test_ingredient_missing_from_the_database(db, milk):
    add_product(db, "1", "דבש טבעי 1 ק\"ג")
    result = link_products(db)
    assert linked(db) == {"דבש טבעי 1 ק\"ג": None}
    assert "honey" in result.unknown
    assert "milk" not in result.unknown
