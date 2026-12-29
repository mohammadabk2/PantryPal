"""The seeded recipes and the tags users pick from. Built from the files, so no database is needed."""

import json
from collections import Counter
from pathlib import Path

import pytest

from app.recommendations.tags import SUGGESTED_TAGS
from app.seed.__main__ import load
from app.seed.schema import LANGUAGES, IngredientPriceSeed, IngredientSeed, RecipeSeed

LOCALES = Path(__file__).resolve().parents[2] / "client" / "src" / "locales"
RECIPES = load("recipes.json", RecipeSeed)
INGREDIENTS = {i.slug: i for i in load("ingredients.json", IngredientSeed)}
SUGGESTED = {tag for tags in SUGGESTED_TAGS.values() for tag in tags}


def test_every_ingredient_exists():
    assert {i.slug for r in RECIPES for i in r.ingredients} <= set(INGREDIENTS)


def test_recipe_tags_are_the_ones_users_can_pick():
    assert {t for r in RECIPES for t in r.tags} == SUGGESTED


@pytest.mark.parametrize("cuisine", ["arab", "jewish", "japanese", "mediterranean"])
def test_cuisine_has_a_real_choice(cuisine):
    assert Counter(t for r in RECIPES for t in r.tags)[cuisine] >= 12


@pytest.mark.parametrize(("tag", "wider"), [("arab", "middle_eastern"), ("jewish", "middle_eastern"), ("japanese", "asian")])
def test_specific_cuisines_keep_the_wider_tag(tag, wider):
    assert [r.slug for r in RECIPES if tag in r.tags and wider not in r.tags] == []


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_tag_is_translated(lang):
    tags = json.loads((LOCALES / lang / "translation.json").read_text(encoding="utf-8"))["tags"]
    assert SUGGESTED <= set(tags)


def test_prices_convert_to_the_units_recipes_use():
    """A price per kg can't be used for a recipe in millilitres, so it would silently cost nothing."""
    from app.recipes.units import Weights

    prices = {p.ingredient: p.unit for p in load("ingredient_prices.json", IngredientPriceSeed)}
    bad = {
        (r.slug, i.slug)
        for r in RECIPES
        for i in r.ingredients
        if i.unit and i.slug in prices and not INGREDIENTS[i.slug].is_staple
        and Weights.of(INGREDIENTS[i.slug]).convert(i.quantity, i.unit, prices[i.slug]) is None
    }
    assert bad == set()
