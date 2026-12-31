"""The package size the scraping bot adds to products (utils/scraping_bot/package_size.py)."""

import json
import sys
from decimal import Decimal as D
from types import ModuleType
from unittest.mock import MagicMock

import pytest

from backend.utils.scraping_bot.constants import TAGS_TO_KEEP_RAMI_LEVI, TaGS_TO_KEEP_SHUFERSAL
from backend.utils.scraping_bot.package_size import add_package_size, package_size, size_from_text


def raw(name="", quantity="", unit="", per="", description=""):
    return {
        "ItemName": name,
        "Quantity": quantity,
        "UnitQty": unit,
        "UnitOfMeasure": per,
        "ManufactureItemDescription": description,
    }


# --- The chain's fields ---


@pytest.mark.parametrize(
    ("quantity", "unit", "per", "expected"),
    [
        ("439.00", "גרם", "100 גרם", (D(439), "g")),
        ("1.43", "קילוגרם", "1קילוגרם", (D(1430), "g")),
        ("60.00", "מיליליטר", "100 מיליליטר", (D(60), "ml")),
        ("1.00", "ליטר", "1ליטר", (D(1000), "ml")),
        ("12.00", "יחידות", "יחידות", (D(12), "pcs")),
        ("1.32", "לא ידוע", "ליטר", (D(1320), "ml")),  # Rami Levy's liters
        ("1.5", 'ק"ג', "", (D(1500), "g")),
        ("500", "Grams", "", (D(500), "g")),
        ("750", "ML", "", (D(750), "ml")),
        ("1,000", "גרם", "", (D(1000), "g")),
        ("1.00", "לא ידוע", "100 קילוגרם", None),  # the price is per 100 kg, not the size
        ("0.00", "ליטר", "1ליטר", None),
        ("-1", "ליטר", "", None),
        ("NaN", "ליטר", "", None),
        ("", "גרם", "", None),
        ("5", "לא ידוע", "1", None),
    ],
)
def test_fields(quantity, unit, per, expected):
    assert package_size(raw("מוצר", quantity, unit, per)) == expected


@pytest.mark.parametrize(
    ("unit", "quantity", "expected"),
    [
        *[(unit, "1", (D(1000), "g")) for unit in ("kg", "KG", 'ק"ג', "ק״ג", "קג", "קילו", "קילוגרם")],
        *[(unit, "500", (D(500), "g")) for unit in ("g", "gram", "grams", "גרם")],
        *[(unit, "1.5", (D(1500), "ml")) for unit in ("L", "l", "liter", "litre", "ליטר")],
        *[(unit, "250", (D(250), "ml")) for unit in ("ml", "ML", 'מ"ל', "מ״ל", "מיליליטר")],
    ],
)
def test_units_are_normalized(unit, quantity, expected):
    """The same in the chain's fields and in a name."""
    assert package_size(raw(quantity=quantity, unit=unit)) == expected
    assert package_size(raw(f"מוצר {quantity} {unit}")) == expected


def test_fields_come_before_the_name():
    assert package_size(raw("יוגורט 20 גרם", "200.00", "גרם", "100 גרם", "יוגורט 20 גרם")) == (D(200), "g")


# --- Listed as 1 piece ---


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("נקניקיות מרגז 500ג קרלוס", (D(500), "g")),
        ('שום ארוז קלוף 1 ק"ג', (D(1000), "g")),
        ('מיץ תפו"ע ולימון 800מ"ל', (D(800), "ml")),
        ("ביצים 12 יח גדול L", (D(12), "pcs")),
        ("כפית קרם 40 יחידות", (D(40), "pcs")),
        ("נייר טישו 5*100יח", (D(500), "pcs")),
        ('בירה בקבוק 330 מ"ל', (D(330), "ml")),  # the product comes first, so it's the beer
        ("כוסמין מלא 500 גרם", (D(500), "g")),  # starts like כוס, but is another word
        # Nothing clear in the name: still 1 piece
        ("עגבניה", (D(1), "pcs")),
        ("לחמניה 1 יח", (D(1), "pcs")),
        ("שישיית סודה 1.5 ליטר", (D(1), "pcs")),
        # The volume is what it can hold
        ('כוס יוקרתית 500 מ"ל', (D(1), "pcs")),
        ("100כוסות לשתיה קרה 180מל", (D(1), "pcs")),
        ('גביע 500 מ"ל 15יחידות', (D(1), "pcs")),
        ("תרמוס TOP 1.8 L", (D(1), "pcs")),
        ("מיקרוגל דיגיטלי 30 ל", (D(1), "pcs")),
        ("ג'ריקן 10 ליטר", (D(1), "pcs")),
        # Not sizes
        ("מפצל חשמל 1 ל 3 בליס", (D(1), "pcs")),  # 1 to 3
        ("סופגניה מעל 25יח מיני", (D(1), "pcs")),  # the price when buying over 25
        ("מגן מזרן 90*200 יחיד", (D(1), "pcs")),  # centimeters
    ],
)
def test_one_piece(name, expected):
    assert package_size(raw(name, "1.00", "יחידות", "יחידות")) == expected


def test_one_piece_with_the_size_in_the_description():
    assert package_size(raw("קפה נמס", "1", "יחידות", description="Coffee 250 g")) == (D(250), "g")


def test_only_one_piece_is_replaced():
    assert package_size(raw("ביצים 12 יח", "10", "יחידות")) == (D(10), "pcs")
    assert package_size(raw("אורז 500 גרם", "1", 'ק"ג')) == (D(1000), "g")


# --- The name ---


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # Hebrew
        ("שעועית שחורה 439 גרם", (D(439), "g")),
        ("עוגיות לקפה 350 גר ז", (D(350), "g")),
        ("לחם מחמצת אגוז+צימוק550ג", (D(550), "g")),
        ('אננס חתוך קפוא 1 ק"ג', (D(1000), "g")),
        ("אורז 1.5 קילו", (D(1500), "g")),
        ('רוטב טבסקו 60 מ"ל', (D(60), "ml")),
        ("רוטב 250 מ״ל", (D(250), "ml")),  # Hebrew quotation mark
        ("קרם קוקוס 1000מל", (D(1000), "ml")),
        ("חלב 3% טרה 2 ליטר", (D(2000), "ml")),
        ("תפוזינה תפוזים 1.5 ל", (D(1500), "ml")),
        ("ביצים 12 יח גדול L", (D(12), "pcs")),
        # English
        ("Pasta 500g", (D(500), "g")),
        ("Rice 1 KG", (D(1000), "g")),
        ("Cola 330 ml", (D(330), "ml")),
        ("Olive oil 0.75 Liter", (D(750), "ml")),
        ("Tortillas 8 pcs", (D(8), "pcs")),
        # Numbers
        ("קמח 1,000 גרם", (D(1000), "g")),
        ("מיץ 1,5 ליטר", (D(1500), "ml")),
        ("מיץ 0,750 ליטר", (D(750), "ml")),
        # Several in a package: everything together
        ('בירה הייניקן פח 6*330מ"ל', (D(1980), "ml")),
        ("טונה במי מלח 140*4 גרם", (D(560), "g")),
        ("Cola 6 x 330 ml", (D(1980), "ml")),
        ("Cola 330ml x 6", (D(1980), "ml")),
        ("טורטיה חיטה 8יח *40 גרם", (D(320), "g")),
        ("חליטת קמומיל 20 שק*1.5ג", (D(30), "g")),
        ("לחמניות 10 יחידות 500 גרם", (D(500), "g")),
        ('חלב 1 ליטר (1000 מ"ל)', (D(1000), "ml")),  # the same size twice
    ],
)
def test_name(name, expected):
    assert size_from_text(name) == expected


@pytest.mark.parametrize(
    "name",
    [
        "",
        "חלב תנובה",
        "גבינה 5%",
        "סרקל מרכך ליטר",  # no number
        "ממרח פיסטוק 300",  # no unit
        "ניילון נצמד 30 מטר",
        "ויטמין C 500 מג",  # milligrams
        "3 גלילים",  # a word that starts with a unit
        "0 גרם",
        "1/2 ליטר",
        "100-150 גרם",
        "500 + 100 גרם",
        "2*3*100 גרם",
        "1.3g x תה ירוק",  # cut in the middle
        "תפוח עץ גאלה *16קג",
        "פיתות עננים רכות 8יח*115",
        "שישיית סודה 1.5 ליטר",  # one bottle or all six?
        'גולדסטאר 330 מ"ל שיש',  # the same, cut off
        "חטיף 20 גרם חלבון",  # the protein in it
        "מארז 200 גרם 300 גרם",
        "שמן 1 ליטר 900 גרם",
    ],
)
def test_unclear_name(name):
    assert size_from_text(name) is None


def test_name_then_description():
    assert package_size(raw("קפה 200 גרם", description="קפה 250 גרם")) == (D(200), "g")
    assert package_size(raw("קפה נמס", description="Coffee 250 g")) == (D(250), "g")


def test_rolls_sold_by_length_are_not_grams():
    assert package_size(raw("נ.טואלט תלת שכבתי32ג LU", "523.00", "מטרים", "מטרים")) is None


# --- What is written to the file ---


def test_item_keeps_its_fields():
    item = raw("שעועית", "439.00", "גרם", "100 גרם")
    assert add_package_size(item) == {**item, "PackageSize": "439", "PackageUnit": "g"}


@pytest.mark.parametrize(("quantity", "expected"), [("1.50", "1.5"), ("100.00", "100"), ("100", "100")])
def test_size_is_a_plain_number(quantity, expected):
    assert add_package_size(raw(quantity=quantity, unit="גרם"))["PackageSize"] == expected


def test_converted_size_is_a_plain_number():
    item = add_package_size(raw(quantity="1.98", unit="ליטר"))
    assert (item["PackageSize"], item["PackageUnit"]) == ("1980", "ml")
    assert (item["Quantity"], item["UnitQty"]) == ("1.98", "ליטר")  # as the chain wrote it


def test_unknown_size_is_left_out():
    item = {"ItemCode": "1", "ItemName": "חלב"}
    assert add_package_size(item) == item


@pytest.fixture
def bot(monkeypatch):
    """getPriceData without its download library, which isn't in the backend's requirements."""
    library = ModuleType("il_supermarket_scarper")
    library.FileTypesFilters = library.ScarpingTask = library.ScraperFactory = MagicMock()
    monkeypatch.setitem(sys.modules, "il_supermarket_scarper", library)
    monkeypatch.delitem(sys.modules, "backend.utils.scraping_bot.getPriceData", raising=False)
    from backend.utils.scraping_bot import getPriceData

    yield getPriceData
    sys.modules.pop("backend.utils.scraping_bot.getPriceData", None)


@pytest.mark.parametrize("tags", [TAGS_TO_KEEP_RAMI_LEVI, TaGS_TO_KEEP_SHUFERSAL])
def test_price_file_to_json(bot, tmp_path, tags):
    xml = tmp_path / "PriceFull.xml"
    xml.write_text(
        """<Root><Items>
        <Item><ItemCode>1</ItemCode><ItemName>חלב</ItemName><ItemPrice>7.1</ItemPrice>
          <UnitQty>לא ידוע</UnitQty><Quantity>1.50</Quantity><UnitOfMeasure>ליטר</UnitOfMeasure></Item>
        <Item><ItemCode>2</ItemCode><ItemName>קפה</ItemName><ItemPrice>20</ItemPrice>
          <ManufactureItemDescription>קפה 200 גרם</ManufactureItemDescription></Item>
        <Item><ItemCode>3</ItemCode><ItemName>לחם</ItemName><ItemPrice>8</ItemPrice></Item>
        </Items></Root>""",
        encoding="utf-8",
    )
    bot.clean_xml_file_whitelist(str(xml), tags, "Shop")
    bot.remove_non_food_items(str(xml))
    output = tmp_path / "merged.json"
    bot.merge_price_files([str(xml)], str(output))

    items = json.loads(output.read_text(encoding="utf-8"))
    sizes = [(i["ItemCode"], i.get("PackageSize"), i.get("PackageUnit")) for i in items]
    assert sizes == [("1", "1500", "ml"), ("2", "200", "g"), ("3", None, None)]
    assert items[0]["Quantity"] == "1.50"
