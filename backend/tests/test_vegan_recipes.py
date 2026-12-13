"""The vegan versions of recipes in the seed: they fit a vegan diet and match the pantry.

Built from the seed files, through the same functions the recipe endpoints use, so no
database is needed.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Contains, DietaryRestriction, Ingredient, Recipe, RecipeIngredient
from app.recipes.diet import FORBIDDEN
from app.recipes.pantry_match import Needed, PantryStock, Status, match
from app.recipes.units import Unit
from app.routers.recipes import _summary
from app.seed.__main__ import load
from app.seed.schema import LANGUAGES, IngredientSeed, RecipeSeed

V = DietaryRestriction
TODAY = date(2026, 12, 12)

# Vegan version -> the recipe it replaces.
VEGAN_VERSIONS = {
    "vegan_malabi": "malabi",
    "vegan_overnight_oats": "overnight_oats",
    "vegan_chickpea_omelette": "cheese_omelette",
}

INGREDIENTS = {i.slug: i for i in load("ingredients.json", IngredientSeed)}
RECIPES = {r.slug: r for r in load("recipes.json", RecipeSeed)}
# Stable ids, so pantry items and recipe lines can point at the same ingredient.
IDS = {slug: uuid.uuid5(uuid.NAMESPACE_URL, slug) for slug in INGREDIENTS}


def build(slug: str) -> Recipe:
    """The seed recipe as the model objects the endpoints work with."""
    seed = RECIPES[slug]
    return Recipe(
        slug=seed.slug,
        title=seed.title,
        servings=seed.servings,
        total_minutes=seed.total_minutes,
        tags=[],
        ingredients=[
            RecipeIngredient(
                ingredient=Ingredient(
                    id=IDS[item.slug],
                    slug=item.slug,
                    name=INGREDIENTS[item.slug].name,
                    contains=[c.value for c in INGREDIENTS[item.slug].contains],
                ),
                optional=item.optional,
            )
            for item in seed.ingredients
        ],
    )


def check(slug: str, *restrictions: DietaryRestriction, lang: str = "en"):
    s = _summary(build(slug), lang, set(restrictions))
    return [r.value for r in s["broken_restrictions"]], s["leave_out"]


# --- the recipes themselves ---


@pytest.mark.parametrize("slug", VEGAN_VERSIONS)
def test_vegan_version_is_in_the_seed_in_every_language(slug):
    recipe = RECIPES[slug]
    original = RECIPES[VEGAN_VERSIONS[slug]]
    for lang in LANGUAGES:
        assert recipe.title[lang] and recipe.title[lang] != original.title[lang], lang
        assert recipe.steps[lang], lang
        for item in recipe.ingredients:
            assert INGREDIENTS[item.slug].name.get(lang), (item.slug, lang)


@pytest.mark.parametrize("slug", VEGAN_VERSIONS)
def test_vegan_version_has_nothing_a_vegan_cant_eat(slug):
    forbidden = FORBIDDEN[V.VEGAN]
    for item in RECIPES[slug].ingredients:  # optional ones too: vegans can't leave them out
        assert not set(INGREDIENTS[item.slug].contains) & forbidden, item.slug


@pytest.mark.parametrize("slug, original", VEGAN_VERSIONS.items())
def test_vegan_version_fits_where_the_original_doesnt(slug, original):
    assert check(slug, V.VEGAN) == ([], [])
    assert check(original, V.VEGAN) == (["vegan"], [])


@pytest.mark.parametrize("slug", VEGAN_VERSIONS)
def test_vegan_version_also_fits_vegetarians_and_dairy_free(slug):
    assert check(slug, V.VEGETARIAN, V.DAIRY_FREE) == ([], [])


def test_nut_free_vegans_get_malabi_and_oats_without_the_nuts():
    assert check("vegan_malabi", V.VEGAN, V.NUT_FREE) == ([], ["Pistachios"])
    assert check("vegan_overnight_oats", V.VEGAN, V.NUT_FREE, lang="he") == ([], ["אגוזי מלך"])


def test_chickpea_omelette_fits_every_restriction():
    assert check("vegan_chickpea_omelette", *DietaryRestriction) == ([], [])


def test_oats_still_have_gluten():
    # Regular rolled oats: the vegan version doesn't make them gluten-free.
    assert check("vegan_overnight_oats", V.VEGAN, V.GLUTEN_FREE) == (["gluten_free"], [])


@pytest.mark.parametrize(
    "slug", ["soy_milk", "plant_yogurt", "chickpea_flour", "nutritional_yeast", "maple_syrup"]
)
def test_plant_based_ingredients_are_vegan(slug):
    assert not set(INGREDIENTS[slug].contains) & FORBIDDEN[V.VEGAN]


def test_vegan_list_shows_the_vegan_versions_and_hides_the_originals():
    """What GET /recipes returns for a vegan user, among these six recipes."""
    slugs = [*VEGAN_VERSIONS, *VEGAN_VERSIONS.values()]
    shown = [s for s in slugs if not _summary(build(s), "en", {V.VEGAN})["broken_restrictions"]]
    assert shown == list(VEGAN_VERSIONS)


# --- pantry matching ---


def needed(recipe: str) -> dict[str, Needed]:
    return {
        item.slug: Needed(IDS[item.slug], item.quantity, item.unit, INGREDIENTS[item.slug].is_staple)
        for item in RECIPES[recipe].ingredients
    }


def stock(slug: str, quantity: str, unit: Unit, expires: date | None = None) -> PantryStock:
    return PantryStock(IDS[slug], Decimal(quantity), unit, expires)


def statuses(recipe: str, pantry: list[PantryStock]) -> dict[str, Status]:
    return {slug: match(n, pantry, TODAY).status for slug, n in needed(recipe).items()}


def test_oats_with_a_full_pantry():
    pantry = [
        stock("rolled_oats", "1", Unit.KG),
        stock("soy_milk", "1", Unit.L),  # recipe wants 120 ml
        stock("plant_yogurt", "500", Unit.G),
        stock("banana", "2", Unit.PCS),
    ]
    s = statuses("vegan_overnight_oats", pantry)
    assert {k: s[k] for k in ("rolled_oats", "soy_milk", "plant_yogurt", "banana")} == dict.fromkeys(
        ("rolled_oats", "soy_milk", "plant_yogurt", "banana"), Status.HAVE
    )
    assert s["maple_syrup"] == Status.MISSING  # optional, not in the pantry


def test_cows_milk_doesnt_count_as_soy_milk():
    s = statuses("vegan_malabi", [stock("milk", "2", Unit.L), stock("coconut_milk", "400", Unit.ML)])
    assert s["soy_milk"] == Status.MISSING
    assert s["coconut_milk"] == Status.HAVE


def test_not_enough_soy_milk_says_how_much_to_buy():
    m = match(needed("vegan_malabi")["soy_milk"], [stock("soy_milk", "250", Unit.ML)], TODAY)
    assert (m.status, m.missing_quantity) == (Status.NOT_ENOUGH, Decimal(350))


def test_expired_plant_yogurt_doesnt_count():
    expired = stock("plant_yogurt", "500", Unit.G, TODAY - timedelta(days=1))
    assert statuses("vegan_overnight_oats", [expired])["plant_yogurt"] == Status.MISSING


def test_omelette_staples_and_chickpea_flour():
    s = statuses("vegan_chickpea_omelette", [stock("chickpea_flour", "500", Unit.G)])
    assert s["chickpea_flour"] == Status.HAVE
    # Salt, pepper, oil and water are staples: assumed to be in the kitchen.
    assert {s[k] for k in ("salt", "black_pepper", "olive_oil", "water")} == {Status.STAPLE}
    assert s["turmeric"] == Status.MISSING
