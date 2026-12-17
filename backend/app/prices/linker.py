"""Links products to the standard ingredient they are, from their names.

The rules are in ingredient_rules.json, tried in order; the first that fits wins, so specific ones
come first (tamari before soy sauce). A rule fits a name that
  - starts with one of the `starts` phrases (whole words; a number before them is skipped),
  - has a word beginning with one of the `with` texts, if there are any,
  - and has no word beginning with one of the `without` texts.
The start decides because chains write the product first: "חלב טרי 3%" is milk, "עוגיות חלב" isn't.

A product no rule fits stays unlinked. That is better than a wrong link, which would give a recipe
a wrong price.
"""

import re
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Ingredient, Product

RULES_FILE = Path(__file__).resolve().parent / "ingredient_rules.json"

_FINAL_LETTERS = str.maketrans("ךםןףץ", "כמנפצ")
_QUOTES = re.compile("[\"'`´׳״’”]")
_WORDS = re.compile(r"[א-ת]+|[a-z]+|\d+")


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient: str  # Ingredient.slug
    starts: Annotated[list[str], Field(min_length=1)]
    with_: Annotated[list[str], Field(alias="with")] = []
    without: list[str] = []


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
        )
        for rule in rules
    )


def find_ingredient(product_name: str) -> str | None:
    """The slug of the ingredient this product is, or None if it isn't one we know."""
    name = re.sub(r"^( \d+)+(?= )", "", normalize(product_name))  # "12 ביצי משק" -> "ביצי משק"
    return next((m.ingredient for m in _matchers() if m.fits(name)), None)


def link_products(db: Session) -> LinkResult:
    """Set every product's ingredient from the rules. Doesn't commit.

    All products, not only new ones, so fixing a rule also fixes the products it got wrong.
    Correct a link in the rules, not in the database: the next run would undo it.
    """
    ids: dict[str, uuid.UUID] = {slug: id_ for slug, id_ in db.execute(select(Ingredient.slug, Ingredient.id))}
    linked = total = 0
    changes = []
    for id_, name, current in db.execute(select(Product.id, Product.name, Product.ingredient_id)):
        slug = find_ingredient(name)
        ingredient_id = ids.get(slug) if slug else None
        total += 1
        linked += ingredient_id is not None
        if ingredient_id != current:
            changes.append({"id": id_, "ingredient_id": ingredient_id})
    if changes:
        db.execute(update(Product), changes)
    unknown = sorted({m.ingredient for m in _matchers()} - ids.keys())
    return LinkResult(linked, total, unknown)
