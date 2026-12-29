"""Links products to the standard ingredient they are, and fixes their package size, from their names.

The rules are in ingredient_rules.json, tried in order; the first that fits wins, so specific ones
come first (tamari before soy sauce). A rule fits a name that
  - starts with one of the `starts` phrases (whole words; a number before them is skipped),
  - has a word beginning with one of the `with` texts, if there are any,
  - and has no word beginning with one of the `without` texts.
The start decides because chains write the product first: "חלב טרי 3%" is milk, "עוגיות חלב" isn't.

A product no rule fits stays unlinked. That is better than a wrong link, which would give a recipe
a wrong price.

The size: chains list a tray of eggs or a bunch of parsley as 1 piece. For linked products it is
replaced by what's inside (see package_contents), so that price / size is the ingredient's price.
"""

import re
import uuid
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Ingredient, Product
from app.recipes.units import Unit, convert

RULES_FILE = Path(__file__).resolve().parent / "ingredient_rules.json"

_FINAL_LETTERS = str.maketrans("ךםןףץ", "כמנפצ")
_QUOTES = re.compile("[\"'`´׳״’”]")
# A weight or a count in a name without quotes. Names are cut at 20-24 characters, so units may be
# too ("5 ק" is 5 kg). "4*100 גרם" isn't a weight we can read.
_WEIGHT = re.compile(r"(?<![\d.*])(\d+(?:\.\d+)?)\s*(קג|ק|גרם|גר|ג)(?![א-ת])")
_COUNT = re.compile(r"(?<![\d.*])(\d+)\s*(?:יח|ביצ|פיתות)")
_WORDS = re.compile(r"[א-ת]+|[a-z]+|\d+")


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient: str  # Ingredient.slug
    starts: Annotated[list[str], Field(min_length=1)]
    with_: Annotated[list[str], Field(alias="with")] = []
    without: list[str] = []
    # About how much a bunch or pack weighs, for products listed as 1 piece with no weight.
    pack_grams: Annotated[Decimal, Field(gt=0)] | None = None
    # For stock powder and concentrate: how much stock 1 g makes. Recipes count the stock itself.
    ml_per_gram: Annotated[Decimal, Field(gt=0)] | None = None


@dataclass(frozen=True)
class LinkResult:
    linked: int  # products that have an ingredient now
    total: int
    unknown: list[str]  # ingredients in the rules that aren't in the database


def normalize(text: str) -> str:
    """The text's words with a space around each, so a word's start can be searched as " text".

    Chains write the same word in different ways, so quotes go (תפו"א, צ'דר), final letters become
    regular ones (a name can be cut mid-word), and numbers are split from letters (זית750מל).
    """
    text = _QUOTES.sub("", text.lower()).translate(_FINAL_LETTERS)
    return f" {' '.join(_WORDS.findall(text))} "


@dataclass(frozen=True)
class _Matcher:
    ingredient: str
    starts: tuple[str, ...]
    with_: tuple[str, ...]
    without: tuple[str, ...]
    pack_grams: Decimal | None
    ml_per_gram: Decimal | None

    def fits(self, name: str) -> bool:
        return (
            name.startswith(self.starts)
            and (not self.with_ or any(text in name for text in self.with_))
            and not any(text in name for text in self.without)
        )


@lru_cache
def _matchers() -> tuple[_Matcher, ...]:
    rules = TypeAdapter(list[Rule]).validate_json(RULES_FILE.read_bytes())
    return tuple(
        _Matcher(
            rule.ingredient,
            tuple(normalize(text) for text in rule.starts),
            tuple(normalize(text).rstrip() for text in rule.with_),
            tuple(normalize(text).rstrip() for text in rule.without),
            rule.pack_grams,
            rule.ml_per_gram,
        )
        for rule in rules
    )


def _find(product_name: str) -> _Matcher | None:
    name = re.sub(r"^( \d+)+(?= )", "", normalize(product_name))  # "12 ביצי משק" -> "ביצי משק"
    return next((m for m in _matchers() if m.fits(name)), None)


def find_ingredient(product_name: str) -> str | None:
    """The slug of the ingredient this product is, or None if it isn't one we know."""
    matcher = _find(product_name)
    return matcher.ingredient if matcher else None


def package_contents(
    name: str, quantity: Decimal | None, unit: str | None, pack_grams: Decimal | None = None
) -> tuple[Decimal, str] | tuple[None, None]:
    """What a product listed in pieces really holds: the weight or count in its name, or the usual
    weight of a pack. None if it's 1 piece and nothing tells what's in it.

    Sizes in other units are right already and are returned as they are.
    """
    if quantity is None or unit is None:
        return None, None
    if unit != Unit.PCS:
        return quantity, unit
    text = _QUOTES.sub("", name)
    if weight := _WEIGHT.search(text):
        return Decimal(weight[1]), (Unit.KG if weight[2].startswith("ק") else Unit.G).value
    if count := _COUNT.search(text):
        return Decimal(count[1]), Unit.PCS.value
    if quantity != 1:
        return quantity, unit
    return (pack_grams, Unit.G.value) if pack_grams else (None, None)


def _contents(
    matcher: _Matcher, name: str, quantity: Decimal | None, unit: str | None
) -> tuple[Decimal, str] | tuple[None, None]:
    """package_contents, with powder counted as the stock it makes (400 g -> 20 l)."""
    quantity, unit = package_contents(name, quantity, unit, matcher.pack_grams)
    if quantity is not None and unit is not None and matcher.ml_per_gram:
        grams = convert(quantity, Unit(unit), Unit.G)
        if grams is not None:  # already in litres: a ready stock, or powder from an earlier run
            return grams * matcher.ml_per_gram / 1000, Unit.L.value
    return quantity, unit


def link_products(db: Session) -> LinkResult:
    """Set every product's ingredient from the rules, and the real size of linked ones. Doesn't commit.

    All products, not only new ones, so fixing a rule also fixes the products it got wrong.
    Correct a link in the rules, not in the database: the next run would undo it.
    The exceptions are `pack_grams` and `ml_per_gram`: changing them doesn't change products that
    already got a size from them.
    """
    ids: dict[str, uuid.UUID] = {slug: id_ for slug, id_ in db.execute(select(Ingredient.slug, Ingredient.id))}
    linked = total = 0
    changes = []
    columns = select(Product.id, Product.name, Product.ingredient_id, Product.quantity, Product.unit)
    for id_, name, *current in db.execute(columns):
        matcher = _find(name)
        ingredient_id = ids.get(matcher.ingredient) if matcher else None
        _, quantity, unit = current
        if ingredient_id is not None:
            quantity, unit = _contents(matcher, name, quantity, unit)
        total += 1
        linked += ingredient_id is not None
        if [ingredient_id, quantity, unit] != current:
            changes.append({"id": id_, "ingredient_id": ingredient_id, "quantity": quantity, "unit": unit})
    if changes:
        db.execute(update(Product), changes)
    unknown = sorted({m.ingredient for m in _matchers()} - ids.keys())
    return LinkResult(linked, total, unknown)
