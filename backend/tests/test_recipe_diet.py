"""Diet checks on whole recipes, through the same function the endpoints use."""

import pytest

from app.models import DietaryRestriction, Ingredient, Recipe, RecipeIngredient
from app.routers.recipes import _summary
from app.seed.__main__ import load
from app.seed.schema import IngredientSeed, RecipeSeed


def recipe(*ingredients):
    """`ingredients`: (contains, optional) pairs. Each ingredient is named after its contains."""
    return Recipe(
        slug="test",
        title={"en": "Test"},
        servings=1,
        total_minutes=1,
        tags=[],
        ingredients=[
            RecipeIngredient(ingredient=Ingredient(name={"en": c}, contains=[c]), optional=optional)
            for c, optional in ingredients
        ],
    )


def check(recipe, *restrictions):
    s = _summary(recipe, "en", {DietaryRestriction(r) for r in restrictions})
    return [r.value for r in s["broken_restrictions"]], s["leave_out"]


@pytest.mark.parametrize(
    "restriction, bad", [("nut_free", "nuts"), ("gluten_free", "gluten"), ("dairy_free", "dairy")]
)
def test_optional_ingredient_is_left_out(restriction, bad):
    assert check(recipe(("egg", False), (bad, True)), restriction) == ([], [bad])
    assert check(recipe(("egg", False), (bad, False)), restriction) == ([restriction], [])
    # One optional and one required: still doesn't fit.
    assert check(recipe((bad, False), (bad, True)), restriction) == ([restriction], [bad])


@pytest.mark.parametrize(
    "restriction, required, optional",
    [
        ("vegan", "gluten", "dairy"),
        ("vegetarian", "gluten", "meat"),
        ("halal", "dairy", "alcohol"),
        ("kosher", "meat", "dairy"),  # only not kosher together
    ],
)
def test_optional_ingredient_breaks_the_diet(restriction, required, optional):
    assert check(recipe((required, False), (optional, True)), restriction) == ([restriction], [])
    assert check(recipe((required, False)), restriction) == ([], [])


def test_strict_restriction_still_breaks_when_the_ingredient_is_left_out():
    assert check(recipe(("gluten", False), ("dairy", True)), "dairy_free", "vegan") == (["vegan"], ["dairy"])


def test_nothing_left_out_without_restrictions():
    assert check(recipe(("egg", False), ("nuts", True))) == ([], [])


# The word each left-out ingredient would appear as in the English, Hebrew and Arabic steps.
WORDS = {
    "walnuts": ("walnut", "אגוז", "الجوز"),
    "pistachios": ("pistachio", "פיסטוק", "فستق"),
    "parmesan": ("parmesan", "פרמזן", "بارميزان"),
    "cheddar": ("chees", "גבינ", "جبن"),
    "pita": ("pita", "פית", "بيتا"),
    "almonds": ("almond", "שקד", "لوز"),
    "pine_nuts": ("pine nut", "צנובר", "صنوبر"),
}


def test_seed_recipes_dont_name_left_out_ingredients_in_their_steps():
    contains = {i.slug: i.contains for i in load("ingredients.json", IngredientSeed)}
    checked = 0
    for r in load("recipes.json", RecipeSeed):
        for item in r.ingredients:
            # Milk and the like may be replaced, so steps say "milk of choice".
            if not item.optional or item.slug == "milk":
                continue
            if not {"nuts", "gluten", "dairy"} & {c.value for c in contains[item.slug]}:
                continue
            words = WORDS[item.slug]  # KeyError: add the new ingredient's words above
            for lang, word in zip(("en", "he", "ar"), words):
                assert word not in " ".join(r.steps[lang]).lower(), (r.slug, lang)
            checked += 1
    assert checked == 15
