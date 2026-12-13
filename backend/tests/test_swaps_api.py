"""GET /api/recipes/{id}/swaps against the real (test) database.

The swap rules name real ingredients (egg, tofu, ...), so these need the seed; the `seeded_db`
fixture (conftest.py) loads it into the test database. The recipes are made by each test. Shared
db/user/AuthClient plumbing is in conftest.py.
"""

import uuid
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import get_db
from app.main import app
from app.models import Ingredient, Recipe, RecipeIngredient, UserDietaryRestriction
from tests.conftest import AuthClient, make_user


@pytest.fixture
def db(seeded_db):
    """The seeded test database: the swap rules reference real ingredients."""
    return seeded_db


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def client(db, user):
    c = AuthClient(db, user)
    yield c
    c.close()


def diet(db, user, *restrictions):
    for r in restrictions:
        db.add(UserDietaryRestriction(user_id=user.id, restriction=r))
    db.flush()


def make_recipe(db, *items):
    """items: (slug, quantity, unit[, optional])."""
    by_slug = {i.slug: i for i in db.scalars(select(Ingredient))}
    recipe = Recipe(
        slug=f"test_{uuid.uuid4().hex[:8]}", title={"en": "Test", "he": "בדיקה"}, steps={"en": ["Cook."]},
        servings=2, total_minutes=10,
    )
    recipe.ingredients = [
        RecipeIngredient(
            ingredient_id=by_slug[slug].id,
            position=n,
            quantity=D(quantity) if quantity else None,
            unit=unit,
            optional=bool(rest and rest[0]),
        )
        for n, (slug, quantity, unit, *rest) in enumerate(items)
    ]
    db.add(recipe)
    db.flush()
    return recipe


def swaps(client, recipe, **params):
    r = client.get(f"/api/recipes/{recipe.id}/swaps", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_vegan_omelette(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"), ("cheddar", "40", "g"), ("onion", "1", "pcs"))
    body = swaps(client, recipe, lang="he")

    assert body["restrictions"] == ["vegan"]
    assert [i["ingredient"]["slug"] for i in body["ingredients"]] == ["egg", "cheddar"]
    egg = body["ingredients"][0]
    assert (D(egg["quantity"]), egg["unit"], egg["breaks"]) == (D(3), "pcs", ["vegan"])
    first = egg["options"][0]
    assert (first["ingredient"]["slug"], first["ingredient"]["name"]) == ("ground_flaxseed", "זרעי פשתן טחונים")
    assert (D(first["quantity"]), first["unit"]) == (D(21), "g")
    assert first["note"].startswith("לאפייה")
    assert body["fits_with_swaps"] is True and body["still_broken"] == []


def test_options_fit_the_whole_diet(db, client, user):
    diet(db, user, "vegan", "gluten_free", "nut_free")
    recipe = make_recipe(db, ("milk", "200", "ml"))
    milk = swaps(client, recipe)["ingredients"][0]
    assert [o["ingredient"]["slug"] for o in milk["options"]] == ["soy_milk", "coconut_milk"]
    assert sorted(milk["breaks"]) == ["vegan"]


def test_no_restrictions_no_swaps(client, db):
    recipe = make_recipe(db, ("egg", "2", "pcs"), ("ground_beef", "500", "g"))
    body = swaps(client, recipe)
    assert body["ingredients"] == [] and body["fits_with_swaps"] is True


def test_recipe_that_already_fits(db, client, user):
    diet(db, user, "vegan")
    body = swaps(client, make_recipe(db, ("onion", "1", "pcs"), ("tomato", "2", "pcs")))
    assert body["ingredients"] == [] and body["fits_with_swaps"] is True


def test_choice_is_checked_again(db, client, user):
    # Kosher: beef with cheese. Any offered swap makes it kosher; check the choice is accepted.
    diet(db, user, "kosher")
    recipe = make_recipe(db, ("ground_beef", "500", "g"), ("cheddar", "80", "g"))
    body = swaps(client, recipe, choose=["ground_beef:mushrooms"])
    assert {i["ingredient"]["slug"] for i in body["ingredients"]} == {"ground_beef", "cheddar"}
    assert body["fits_with_swaps"] is True


def test_bad_choices_are_ignored(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("milk", "200", "ml"))
    assert swaps(client, recipe, choose=["milk:butter", "nonsense"])["fits_with_swaps"] is True


def test_names_follow_the_language(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("milk", "200", "ml"))
    assert swaps(client, recipe, lang="ar")["ingredients"][0]["ingredient"]["name"] == "حليب"
    assert swaps(client, recipe, lang="en")["ingredients"][0]["options"][0]["ingredient"]["name"] == "Soy milk"


def test_recipe_is_not_changed(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"))
    swaps(client, recipe)
    db.expire_all()
    stored = db.get(Recipe, recipe.id)
    assert [(ri.ingredient.slug, ri.quantity, ri.unit) for ri in stored.ingredients] == [("egg", D(3), "pcs")]


def test_unknown_recipe(client):
    assert client.get(f"/api/recipes/{uuid.uuid4()}/swaps").status_code == 404


def test_needs_login(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        assert TestClient(app).get(f"/api/recipes/{uuid.uuid4()}/swaps").status_code == 401
    finally:
        app.dependency_overrides.clear()
