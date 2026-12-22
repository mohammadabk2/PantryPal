"""An ingredient's teaspoon and piece weights, through the API: a pantry kept in grams covers a
recipe written in teaspoons or pieces (recipe page, cooking, recommendations).

The conversions themselves are in test_units.py; matching and cooking in test_pantry_match.py and
test_cook_recipe.py.
"""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from app.models import Ingredient, PantryItem, Recipe, RecipeIngredient
from tests.conftest import AuthClient, make_user


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def client(db, user):
    c = AuthClient(db, user)
    yield c
    c.close()


@pytest.fixture
def spiced_onions(db):
    """1 tsp of cumin (2.1 g a teaspoon) and 2 onions (150 g each)."""
    cumin = Ingredient(slug="cumin", name={"en": "Cumin"}, default_unit="g", tsp_grams=D("2.1"))
    onion = Ingredient(slug="onion", name={"en": "Onion"}, default_unit="pcs", piece_grams=D("150"))
    db.add_all([cumin, onion])
    db.flush()
    recipe = Recipe(
        slug="spiced_onions", title={"en": "Spiced onions"}, steps={"en": ["Cook."]}, servings=1, total_minutes=10,
        ingredients=[
            RecipeIngredient(ingredient_id=cumin.id, position=0, quantity=D("1"), unit="tsp"),
            RecipeIngredient(ingredient_id=onion.id, position=1, quantity=D("2"), unit="pcs"),
        ],
    )
    db.add(recipe)
    db.flush()
    return recipe, cumin, onion


def stock(db, user, ingredient, quantity, unit):
    item = PantryItem(
        user_id=user.id, name=ingredient.slug, quantity=D(quantity), unit=unit,
        expiration_date=date.today() + timedelta(days=30), ingredient_id=ingredient.id,
    )
    db.add(item)
    db.flush()
    return item


def test_recipe_page_sees_grams_and_kilos_as_enough(client, db, user, spiced_onions):
    recipe, cumin, onion = spiced_onions
    stock(db, user, cumin, "50", "g")
    stock(db, user, onion, "1", "kg")

    ingredients = client.get(f"/api/recipes/{recipe.id}").json()["ingredients"]
    assert {i["ingredient"]["slug"]: i["status"] for i in ingredients} == {"cumin": "have", "onion": "have"}


def test_cooking_takes_grams_for_teaspoons_and_pieces(client, db, user, spiced_onions):
    recipe, cumin, onion = spiced_onions
    jar = stock(db, user, cumin, "50", "g")
    bag = stock(db, user, onion, "1", "kg")

    r = client.post(f"/api/me/recipes/{recipe.id}/cook", json={"servings": 1})
    assert r.status_code == 200, r.text
    assert r.json()["not_taken"] == []
    db.refresh(jar)
    db.refresh(bag)
    assert jar.quantity == D("47.900")  # 50 g − 1 tsp (2.1 g)
    assert bag.quantity == D("0.700")  # 1 kg − 2 onions (300 g)


def test_recommendations_count_the_recipe_as_fully_at_home(client, db, user, spiced_onions):
    recipe, cumin, onion = spiced_onions
    stock(db, user, cumin, "50", "g")
    stock(db, user, onion, "1", "kg")

    [result] = [r for r in client.get("/api/recipes/recommendations").json() if r["id"] == str(recipe.id)]
    assert result["score"]["contributions"]["pantry"] == pytest.approx(1.0)  # weight 1 × fully covered
    assert result["score"]["contributions"]["missing"] == 0
    assert result["estimated_cost"] == 0
