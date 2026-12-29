"""Ingredient swaps: cooking a recipe with substitutes that fit the user's diet.

The rules (which ingredient can replace which, and how much of it) are in
app/seed/data/ingredient_swaps.json. Whether a substitute fits a diet isn't written there: it's
worked out from the substitute's `contains`, the same way diet.py decides whether a recipe fits.
So oat milk is offered to a vegan but not to someone gluten-free.

For each recipe ingredient that breaks one of the user's restrictions, suggest_swaps lists the
substitutes that fit all of them and work out an amount for this recipe. It then checks the whole
recipe again with diet.py, with the first substitute of each ingredient, to say whether the swaps
make the recipe fit.

No database here, and nothing is changed: the recipe passed in stays as it is, and the result
is a separate, read-only description of the swaps.
"""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path

from pydantic import TypeAdapter

from app.models import Contains, DietaryRestriction
from app.recipes.diet import broken_restrictions, leave_out, recipe_broken_restrictions, recipe_contains
from app.recipes.units import NO_WEIGHTS, Unit, Weights
from app.seed.schema import IngredientSwapsSeed, SwapSeed

SWAPS_FILE = Path(__file__).resolve().parent.parent / "seed" / "data" / "ingredient_swaps.json"

# Numeric(10, 3), like the other quantity columns.
_STEP = Decimal("0.001")

# Kosher forbids meat or poultry together with dairy (see diet.py), which no single ingredient breaks.
_KOSHER_MEAT = frozenset({Contains.MEAT, Contains.POULTRY})


@dataclass(frozen=True)
class IngredientInfo:
    """What swaps need to know about an ingredient."""

    slug: str
    contains: frozenset[str]
    default_unit: Unit


@dataclass(frozen=True)
class RecipeLine:
    """One ingredient of the recipe, as it is written."""

    slug: str
    contains: frozenset[str]
    quantity: Decimal | None  # None: "to taste"
    unit: Unit | None
    optional: bool = False
    weights: Weights = NO_WEIGHTS  # the ingredient's, so a rule "per 1 pcs" works for grams too


@dataclass(frozen=True)
class SwapOption:
    """A substitute for one recipe ingredient, with the amount to use instead."""

    slug: str
    quantity: Decimal | None  # None when the original is "to taste"
    unit: Unit | None
    note: Mapping[str, str] | None  # language -> how to use it


@dataclass(frozen=True)
class IngredientSwaps:
    """A recipe ingredient that breaks the user's diet, and what can replace it."""

    slug: str
    breaks: frozenset[DietaryRestriction]
    options: tuple[SwapOption, ...]  # best first; empty when nothing fits


@dataclass(frozen=True)
class SwapPlan:
    ingredients: tuple[IngredientSwaps, ...]  # in recipe order
    # What the recipe still breaks with the `picked` substitutes (diet.py).
    still_broken: frozenset[DietaryRestriction]
    # Original slug -> the substitute to use: the user's pick, else the first option. An
    # ingredient with no options, or that the user keeps, isn't here.
    picked: Mapping[str, SwapOption] = field(default_factory=dict)

    @property
    def fits_with_swaps(self) -> bool:
        return not self.still_broken


# ---------- Loading the rules ----------


@cache
def load_swap_rules(path: Path = SWAPS_FILE) -> Mapping[str, tuple[SwapSeed, ...]]:
    """Ingredient slug -> its substitutes, best first. Read and checked once, then cached."""
    entries = TypeAdapter(list[IngredientSwapsSeed]).validate_python(
        json.loads(path.read_text(encoding="utf-8"))
    )
    rules: dict[str, tuple[SwapSeed, ...]] = {}
    for entry in entries:
        if entry.ingredient in rules:
            raise ValueError(f"{path.name}: {entry.ingredient} is listed twice")
        rules[entry.ingredient] = tuple(entry.swaps)
    return rules


# ---------- The steps ----------


def breaking_restrictions(
    line: RecipeLine, recipe: Iterable[RecipeLine], restrictions: Iterable[DietaryRestriction]
) -> frozenset[DietaryRestriction]:
    """The user's restrictions this ingredient breaks in this recipe.

    Most come from the ingredient alone (vegan: egg). Kosher also breaks when a recipe has both
    meat and dairy: then each of those ingredients counts, since swapping either one fixes it.
    """
    restrictions = set(restrictions)
    broken = set(broken_restrictions(recipe_contains([line.contains]), restrictions))
    if DietaryRestriction.KOSHER in restrictions:
        everything = recipe_contains(other.contains for other in recipe)
        mine = recipe_contains([line.contains])
        if everything & _KOSHER_MEAT and Contains.DAIRY in everything and (mine & _KOSHER_MEAT or Contains.DAIRY in mine):
            broken.add(DietaryRestriction.KOSHER)
    return frozenset(broken)


def substitute_fits_diet(
    substitute: IngredientInfo, restrictions: Iterable[DietaryRestriction]
) -> bool:
    """The substitute alone breaks none of the user's restrictions."""
    return not broken_restrictions(recipe_contains([substitute.contains]), restrictions)


def swap_amount(line: RecipeLine, rule: SwapSeed) -> tuple[Decimal | None, Unit | None] | None:
    """How much of the substitute replaces this line, or None if it can't be worked out here.

    - Default: the same amount, in the recipe's unit.
    - `ratio`: that many times the amount, in the recipe's unit.
    - `per`/`use`: the recipe's amount in `per`'s unit, times use/per, in `use`'s unit. None when
      the recipe's unit can't be converted to `per`'s (the rule is per piece, the recipe is in grams).

    A "to taste" line gives a "to taste" substitute.
    """
    if line.quantity is None or line.unit is None:
        return None, None
    if rule.per is not None and rule.use is not None:
        in_per_unit = line.weights.convert(line.quantity, line.unit, rule.per.unit)
        if in_per_unit is None:
            return None
        return _round(in_per_unit / rule.per.quantity * rule.use.quantity), rule.use.unit
    return _round(line.quantity * (rule.ratio or Decimal(1))), line.unit


def suggest_swaps(
    recipe: Iterable[RecipeLine],
    restrictions: Iterable[DietaryRestriction],
    ingredients: Mapping[str, IngredientInfo],
    rules: Mapping[str, tuple[SwapSeed, ...]] | None = None,
    choices: Mapping[str, str] | None = None,
) -> SwapPlan:
    """The substitutes that make a recipe fit the user's diet. Changes nothing.

    `ingredients` must hold every substitute the rules name (in practice: all ingredients).
    Optional ingredients the diet already leaves out (nut-, gluten-, dairy-free) need no swap.
    `choices` (original slug -> substitute slug) is what the user picked; the recipe is checked
    again with those, and with the first option for the rest. Choosing the original itself
    ("egg" -> "egg") keeps it. Any other choice that isn't one of the options is ignored.
    """
    recipe = tuple(recipe)
    restrictions = frozenset(restrictions)
    rules = load_swap_rules() if rules is None else rules

    found: list[IngredientSwaps] = []
    for line in recipe:
        if leave_out(line.contains, line.optional, restrictions):
            continue
        breaks = breaking_restrictions(line, recipe, restrictions)
        if not breaks:
            continue
        options = []
        for rule in rules.get(line.slug, ()):
            substitute = ingredients.get(rule.with_)
            if substitute is None or not substitute_fits_diet(substitute, restrictions):
                continue
            amount = swap_amount(line, rule)
            if amount is None:
                continue  # the amount can't be worked out for this recipe's unit
            options.append(SwapOption(substitute.slug, amount[0], amount[1], rule.note))
        found.append(IngredientSwaps(line.slug, breaks, tuple(options)))

    picked = _pick(found, choices or {})
    return SwapPlan(tuple(found), _check_again(recipe, picked, restrictions, ingredients), picked)


def _pick(found: list[IngredientSwaps], choices: Mapping[str, str]) -> dict[str, SwapOption]:
    """The option the user chose for each ingredient, else its first one. Left out if they keep the original."""
    return {
        f.slug: next((o for o in f.options if o.slug == choices.get(f.slug)), f.options[0])
        for f in found
        if f.options and choices.get(f.slug) != f.slug
    }


def _check_again(
    recipe: tuple[RecipeLine, ...],
    picked: Mapping[str, SwapOption],
    restrictions: frozenset[DietaryRestriction],
    ingredients: Mapping[str, IngredientInfo],
) -> frozenset[DietaryRestriction]:
    """What the recipe still breaks with the picked substitutes, by diet.py."""
    swapped = [
        (ingredients[picked[line.slug].slug].contains if line.slug in picked else line.contains, line.optional)
        for line in recipe
    ]
    return frozenset(recipe_broken_restrictions(swapped, restrictions))


def _round(quantity: Decimal) -> Decimal:
    return quantity.quantize(_STEP, rounding=ROUND_HALF_UP)
