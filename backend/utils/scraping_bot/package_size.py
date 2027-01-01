"""Finds how much one package of a product holds, e.g. 1500 ml, from a chain's price file.

The chains' own fields are used first (Quantity with UnitQty or UnitOfMeasure). If they don't
give a size, it is read from the product's name, then from its description. When those are
unclear too, the size is left out: no size is better than a wrong one.

Chains also list many packages as 1 piece. That says nothing about what's inside, so a clear size
in the name comes before it: "נקניקיות 500ג" is 500 g and "ביצים 12 יח" is 12 pcs.

The size is everything in the package, as the chains count it: "6*330 מ"ל" is 1980 ml.
It is always in g, ml or pcs, so sizes can be compared: 1 kg is 1000 g and 1.5 l is 1500 ml.
"""

import re
from decimal import Decimal

from backend.app.recipes.units import Unit, UnitKind, to_base

# How the units are written, without quotes (ק"ג is קג) and in lowercase. The short Hebrew ones
# are words cut off at the end of a name.
UNIT_NAMES = {
    Unit.G: ["גרם", "גרמים", "גר", "ג", "g", "gr", "gram", "grams"],
    Unit.KG: ["קילוגרם", "קילוגרמים", "קילו", "קג", "kg", "kgs", "kilo", "kilogram", "kilograms"],
    Unit.ML: ["מיליליטר", "מיליליטרים", "מל", "ml", "milliliter", "milliliters", "millilitre", "millilitres"],
    Unit.L: ["ליטר", "ליטרים", "ליט", "לי", "ל", "l", "lt", "ltr", "liter", "liters", "litre", "litres"],
    Unit.PCS: ["יחידות", "יחידה", "יחיד", "יחי", "יח", "pcs", "pc", "piece", "pieces", "unit", "units"],
}
_UNITS = {name: unit for unit, names in UNIT_NAMES.items() for name in names}
# The unit every size of a kind is given in. The same ones to_base() converts to.
_BASE_UNITS = {UnitKind.MASS: Unit.G, UnitKind.VOLUME: Unit.ML, UnitKind.COUNT: Unit.PCS}

_QUOTES = re.compile("[\"'`´׳״’”]")
# Spaces around a sign between two numbers: "6 x 330" -> "6x330".
_SIGN_SPACES = re.compile(r"(?<=\d)\s*([*x×/+-])\s*(?=\d)")

_NUMBER = r"\d+(?:[.,]\d+)*"
# "500 גרם", "6*330 מל", "8יח*40 גרם", "25שק*1.5ג" (tea bags), "330 מל*6". Not the end of something
# longer, like "1/2 ליטר" or "100-150 גרם", not a multiplication cut in the middle, like "1.3g x",
# and not how much protein is in it ("20 גרם חלבון").
_SIZE = re.compile(
    rf"(?<![\d.,*×])(?<!\d[x/+-])(?:(?P<times>{_NUMBER})\s*(?:יח[א-ת]*|שק[א-ת]*|י|ש)?\s*[*x×]\s*)?"
    rf"(?P<number>{_NUMBER})\s*(?P<unit>{'|'.join(sorted(_UNITS, key=len, reverse=True))})(?![א-תa-z])"
    rf"(?:\s*[*x×]\s*(?P<packs>\d+)(?![\d.,]))?(?!\s*(?:[*x×]|חלבון|protein))"
)
# "A pack of six 1.5 l": the size is of one bottle or of all of them, the name doesn't say.
# "שיש" at the end is "שישייה" cut off.
_PACK_WORDS = re.compile(r"(?<![א-ת])(?:זוג|שלישי|רביעי|חמישי|שישי|שמיני|שיש\s*$)")
# Things whose volume is what they can hold ("כוס 500 מל"), or that aren't sold by volume at all
# ("מפצל 1 ל 3" is 1 to 3). Only at the start of a name, where chains write the product itself:
# "בירה בקבוק 330 מל" is 330 ml of beer. Without quotes, like the text they are searched in.
_HOLDERS = re.compile(
    r"^[\s\d]*(?:כוס|כוסות|ספל|ספלים|גביע|גביעים|גביעי|בקבוק|בקבוקים|בקבוקי|תרמוס|קנקן|דקנטר|קומקום|"
    r"קופסה|קופסא|קופסת|קופסאות|מיכל|מיכלים|מיכלי|צנצנת|צנצנות|קערה|קערת|קערות|סיר|סירים|דלי|פח|"
    r"ארגז|גריקן|אגרטל|צידנית|בלון|מיקרוגל|מפצל)(?![א-ת])"
)
# "מעל 25 יח" is a condition for the price, not what's inside.
_OVER = re.compile(r"(?<![א-ת])מעל\s*\d")
_MAX_COUNT = 1000  # more is a measurement: "מגן מזרן 90*200 יחיד" is a single bed's

Size = tuple[Decimal, Unit]
_ONE_PIECE: Size = (Decimal(1), Unit.PCS)


def _normalize(text: str) -> str:
    return _SIGN_SPACES.sub(r"\1", _QUOTES.sub("", text.lower()))


def _number(text: str) -> Decimal | None:
    """A positive number, or None. A comma is for thousands in "1,000" and a decimal point in "1,5"."""
    text = text.strip()
    if re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+(\.\d+)?", text):
        text = text.replace(",", "")
    text = text.replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d+)?", text, re.ASCII):
        return None
    return Decimal(text) or None


def _unit(text: str) -> Unit | None:
    """The unit in a field: "גרם", "ק"ג", "1ליטר". None for "100 גרם", which is a price per 100 g."""
    return _UNITS.get(re.sub(r"^1(?!\d)\s*", "", _normalize(text).strip()).rstrip("."))


def _in_base_unit(quantity: Decimal, unit: Unit) -> Size:
    """(1.5, l) -> (1500, ml)"""
    base, kind = to_base(quantity, unit)
    return base, _BASE_UNITS[kind]


def _sold_by_length(item: dict[str, str]) -> bool:
    """Paper and foil. Their names count rolls as "32ג", which looks like grams."""
    return any("מטר" in item.get(field, "") for field in ("UnitQty", "UnitOfMeasure"))


def size_from_fields(item: dict[str, str]) -> Size | None:
    """The size from the chain's own fields."""
    quantity = _number(item.get("Quantity", ""))
    # Rami Levy writes liters as an unknown UnitQty ("לא ידוע"); only UnitOfMeasure has the unit.
    unit = _unit(item.get("UnitQty", "")) or _unit(item.get("UnitOfMeasure", ""))
    return _in_base_unit(quantity, unit) if quantity and unit else None


def size_from_text(text: str) -> Size | None:
    """The size written in a name or description, or None if there isn't exactly one."""
    text = _normalize(text)
    sizes: list[Size] = []
    for match in _SIZE.finditer(text):
        size = _number(match["number"])
        times = _number(match["times"] or "1")
        packs = _number(match["packs"] or "1")
        if not (size and times and packs):
            return None
        unit = _UNITS[match["unit"]]
        if unit == Unit.PCS and match["packs"]:  # "8יח*115": the weight of each, without its unit
            return None
        if times == packs == 1 and _PACK_WORDS.search(text):
            return None
        sizes.append(_in_base_unit(size * times * packs, unit))

    # "10 יחידות 500 גרם": the weight says more than the count.
    sizes = [s for s in sizes if s[1] != Unit.PCS] or sizes
    if len(set(sizes)) != 1:  # "1 ליטר (1000 מל)" is one size written twice
        return None
    return sizes[0]


def contents_from_text(text: str) -> Size | None:
    """What's inside a product the chain lists as 1 piece, or None if the text doesn't clearly say."""
    size = size_from_text(text)
    if size is None:
        return None
    quantity, unit = size
    text = _normalize(text)
    if unit == Unit.ML and _HOLDERS.search(text):
        return None
    if unit == Unit.PCS and (quantity > _MAX_COUNT or _OVER.search(text)):
        return None
    return size


def package_size(item: dict[str, str]) -> Size | None:
    if _sold_by_length(item):
        return None
    if size_from_fields(item) == _ONE_PIECE:
        return (
            contents_from_text(item.get("ItemName", ""))
            or contents_from_text(item.get("ManufactureItemDescription", ""))
            or _ONE_PIECE
        )
    return (
        size_from_fields(item)
        or size_from_text(item.get("ItemName", ""))
        or size_from_text(item.get("ManufactureItemDescription", ""))
    )


def add_package_size(item: dict[str, str]) -> dict[str, str]:
    """The item with PackageSize ("1500") and PackageUnit ("g", "ml" or "pcs"), if its size is known."""
    size = package_size(item)
    if size is None:
        return item
    quantity, unit = size
    text = f"{quantity:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")  # "439.00" -> "439"
    return {**item, "PackageSize": text, "PackageUnit": unit.value}
