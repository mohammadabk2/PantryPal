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
from app.models import Ingredient, PantryItem, Recipe, RecipeIngredient, UserDietaryRestriction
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


# ---------- The shopping list and cooking use the swaps ----------


def stock(db, user, slug, quantity, unit):
    ingredient = db.scalar(select(Ingredient).where(Ingredient.slug == slug))
    item = PantryItem(user_id=user.id, name=slug, quantity=D(quantity), unit=unit, ingredient_id=ingredient.id)
    db.add(item)
    db.flush()
    return item


def missing(client, recipe, **params):
    r = client.get(f"/api/me/recipes/{recipe.id}/missing", params=params)
    assert r.status_code == 200, r.text
    return {m["ingredient"]["slug"]: (D(m["quantity"]), m["unit"]) for m in r.json()}


def add_missing(client, recipe, **body):
    r = client.post(f"/api/me/shopping-list-items/from-recipe/{recipe.id}", json=body)
    assert r.status_code == 200, r.text
    return {i["ingredient"]["slug"]: (D(i["quantity"]), i["unit"]) for i in r.json()}


def cook(client, recipe, **body):
    r = client.post(f"/api/me/recipes/{recipe.id}/cook", json={"servings": 2, **body})
    assert r.status_code == 200, r.text
    return r.json()


def test_shopping_uses_the_picked_swap(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"), ("onion", "1", "pcs"))
    expected = {"tofu": (D(150), "g"), "onion": (D(1), "pcs")}
    assert missing(client, recipe, choose="egg:tofu") == expected
    assert add_missing(client, recipe, swaps={"egg": "tofu"}) == expected
    # Scaled to the servings after swapping.
    assert missing(client, recipe, choose="egg:tofu", servings=4)["tofu"] == (D(300), "g")


def test_first_swap_is_used_when_none_or_a_bad_one_is_picked(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"))
    flaxseed = {"ground_flaxseed": (D(21), "g")}
    assert missing(client, recipe) == flaxseed
    assert add_missing(client, recipe, swaps={"egg": "ground_beef"}) == flaxseed


def test_original_is_used_without_restrictions(db, client, user):
    recipe = make_recipe(db, ("egg", "3", "pcs"))
    assert missing(client, recipe, choose="egg:tofu") == {"egg": (D(3), "pcs")}
    eggs = stock(db, user, "egg", "4", "pcs")
    cook(client, recipe, swaps={"egg": "tofu"})
    assert eggs.quantity == 1


def test_only_the_missing_part_of_a_swap_is_bought(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"))
    stock(db, user, "tofu", "100", "g")
    stock(db, user, "egg", "12", "pcs")  # doesn't help
    assert missing(client, recipe, choose="egg:tofu") == {"tofu": (D(50), "g")}


def test_swap_the_recipe_already_uses_is_added_up(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("tofu", "100", "g"), ("egg", "3", "pcs"))
    stock(db, user, "tofu", "150", "g")  # enough for either, not for both
    assert missing(client, recipe, choose="egg:tofu") == {"tofu": (D(100), "g")}
    # The recipe page agrees.
    options = swaps(client, recipe)["ingredients"][0]["options"]
    tofu = next(o for o in options if o["ingredient"]["slug"] == "tofu")
    assert (D(tofu["quantity"]), tofu["status"], D(tofu["missing_quantity"])) == (D(150), "not_enough", D(100))


def test_cooking_takes_the_swap(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"))
    tofu, eggs = stock(db, user, "tofu", "400", "g"), stock(db, user, "egg", "12", "pcs")
    result = cook(client, recipe, swaps={"egg": "tofu"})
    assert (tofu.quantity, eggs.quantity) == (D(250), D(12))
    assert [i["name"] for i in result["pantry_items"]] == ["tofu"] and result["not_taken"] == []


def test_cooking_names_the_swap_the_pantry_lacked(db, client, user):
    diet(db, user, "vegan")
    result = cook(client, make_recipe(db, ("egg", "3", "pcs")))
    assert [(n["ingredient"]["slug"], D(n["quantity"])) for n in result["not_taken"]] == [("ground_flaxseed", D(21))]


def test_options_show_the_pantry(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"))
    stock(db, user, "tofu", "1", "kg")
    status = {o["ingredient"]["slug"]: o["status"] for o in swaps(client, recipe)["ingredients"][0]["options"]}
    assert status["tofu"] == "have" and status["ground_flaxseed"] == "missing"


def test_left_out_ingredients_arent_swapped_or_bought(db, client, user):
    diet(db, user, "dairy_free")
    recipe = make_recipe(db, ("onion", "1", "pcs"), ("cheddar", "40", "g", True))
    assert missing(client, recipe) == {"onion": (D(1), "pcs")}


def test_keeping_the_original(db, client, user):
    diet(db, user, "vegan")
    recipe = make_recipe(db, ("egg", "3", "pcs"), ("milk", "200", "ml"))
    body = swaps(client, recipe, choose="egg:egg")
    assert (body["fits_with_swaps"], body["still_broken"]) == (False, ["vegan"])
    assert body["ingredients"][0]["options"]  # still offered, to change their mind
    expected = {"egg": (D(3), "pcs"), "soy_milk": (D(200), "ml")}  # milk is still swapped
    assert missing(client, recipe, choose="egg:egg") == expected
    assert add_missing(client, recipe, swaps={"egg": "egg"}) == expected

    eggs = stock(db, user, "egg", "4", "pcs")
    cook(client, recipe, swaps={"egg": "egg"})
    assert eggs.quantity == 1


@pytest.mark.parametrize(("keep", "bought"), [("ground_beef", {"ground_beef", "plant_cheese"}), ("cheddar", {"brown_lentils", "cheddar"})])
def test_kosher_needs_only_one_of_meat_and_dairy_swapped(db, client, user, keep, bought):
    diet(db, user, "kosher")
    recipe = make_recipe(db, ("ground_beef", "500", "g"), ("cheddar", "80", "g"))
    assert swaps(client, recipe, choose=f"{keep}:{keep}")["fits_with_swaps"] is True
    assert set(missing(client, recipe, choose=f"{keep}:{keep}")) == bought
