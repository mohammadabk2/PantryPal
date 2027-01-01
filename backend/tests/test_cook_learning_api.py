"""POST /api/me/recipes/{id}/cook records the cook and learns the user's feature weights.

Each test builds a small kitchen of its own (a few ingredients and recipes), so the cooked recipe
has alternatives to be compared with. The learning rules themselves are in test_learning.py.
"""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.models import (
    CookHistory,
    Feature,
    Ingredient,
    IngredientPrice,
    PantryItem,
    Recipe,
    RecipeIngredient,
    UserFeatureWeight,
)
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS
from app.recommendations.weights import get_feature_weights, save_feature_weights
from tests.conftest import AuthClient, make_user

# Ingredient slug -> unit; each recipe: slug -> [(ingredient, quantity)].
INGREDIENTS = {"egg": "pcs", "milk": "ml", "cheddar": "g", "rice": "g", "beans": "g", "lentils": "g", "onion": "pcs"}
RECIPES = {
    "omelette": [("egg", "2"), ("milk", "100"), ("cheddar", "50")],
    "rice_and_beans": [("rice", "200"), ("beans", "200")],
    "lentil_soup": [("lentils", "200"), ("onion", "1")],
    "cheesy_rice": [("rice", "200"), ("cheddar", "30")],
}


@pytest.fixture
def ingredients(db):
    made = {slug: Ingredient(slug=slug, name={"en": slug}, default_unit=unit) for slug, unit in INGREDIENTS.items()}
    db.add_all(made.values())
    db.flush()
    return made


@pytest.fixture
def recipes(db, ingredients):
    made = {}
    for slug, lines in RECIPES.items():
        made[slug] = Recipe(
            slug=slug, title={"en": slug}, steps={"en": ["Cook."]}, servings=1, total_minutes=10,
            ingredients=[
                RecipeIngredient(
                    ingredient_id=ingredients[name].id, position=n, quantity=D(qty), unit=INGREDIENTS[name]
                )
                for n, (name, qty) in enumerate(lines)
            ],
        )
    db.add_all(made.values())
    db.flush()
    return made


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def client(db, user, recipes):
    c = AuthClient(db, user)
    yield c
    c.close()


def stock(db, user, slug, quantity, days_left):
    """Put an ingredient into the user's pantry, expiring in `days_left` days."""
    ingredient = db.scalar(select(Ingredient).where(Ingredient.slug == slug))
    db.add(
        PantryItem(
            user_id=user.id,
            name=slug,
            quantity=D(quantity),
            unit=ingredient.default_unit,
            expiration_date=date.today() + timedelta(days=days_left),
            ingredient_id=ingredient.id,
        )
    )
    db.flush()


def recipe_id(db, slug):
    return db.scalar(select(Recipe.id).where(Recipe.slug == slug))


@pytest.fixture
def omelette_pantry(db, user, ingredients):
    """Everything for the omelette, expiring tomorrow, and some rice that keeps."""
    stock(db, user, "egg", "12", 1)
    stock(db, user, "milk", "1000", 1)
    stock(db, user, "cheddar", "200", 1)
    stock(db, user, "rice", "1000", 300)


def cook(client, db, slug, servings=1):
    r = client.post(f"/api/me/recipes/{recipe_id(db, slug)}/cook", json={"servings": servings})
    assert r.status_code == 200, r.text
    return r.json()


def stored_weights(db, user):
    rows = db.execute(
        select(UserFeatureWeight.feature, UserFeatureWeight.weight).where(UserFeatureWeight.user_id == user.id)
    )
    return dict(rows.all())


def test_cooking_what_uses_up_expiring_food_raises_expiring_and_pantry(client, db, user, omelette_pantry):
    learned = cook(client, db, "omelette")["learned"]

    assert learned[Feature.EXPIRING] > 0
    assert learned[Feature.PANTRY] > 0
    weights = get_feature_weights(db, user.id)
    for feature, delta in learned.items():
        assert weights[Feature(feature)] == pytest.approx(DEFAULT_FEATURE_WEIGHTS[Feature(feature)] + delta)


def test_cook_is_recorded_with_what_it_taught(client, db, user, omelette_pantry):
    learned = cook(client, db, "omelette", servings=2)["learned"]

    [entry] = db.scalars(select(CookHistory).where(CookHistory.user_id == user.id)).all()
    assert entry.recipe_id == recipe_id(db, "omelette")
    assert entry.servings == 2
    assert entry.weight_change == pytest.approx(learned)
    assert entry.reverted is False


def test_only_weights_that_differ_from_the_default_are_stored(client, db, user, omelette_pantry):
    learned = cook(client, db, "omelette")["learned"]

    stored = stored_weights(db, user)
    assert set(stored) == set(learned)
    for feature, weight in stored.items():
        assert weight != pytest.approx(DEFAULT_FEATURE_WEIGHTS[Feature(feature)])


def test_cost_is_learned_only_when_prices_are_loaded(client, db, user, ingredients, omelette_pantry):
    cook(client, db, "omelette")
    assert Feature.COST not in stored_weights(db, user)  # no prices: nothing to learn about cost

    db.add(IngredientPrice(ingredient_id=ingredients["beans"].id, price=D("12.00"), unit="kg", source="test"))
    db.flush()
    cook(client, db, "omelette")
    assert stored_weights(db, user)[Feature.COST] > DEFAULT_FEATURE_WEIGHTS[Feature.COST]


def test_learning_uses_the_pantry_from_before_cooking(client, db, user, ingredients):
    # Two eggs, expiring tomorrow: cooking uses them up. Measured afterwards, the omelette would no
    # longer use expiring food, and expiring would go down instead of up.
    stock(db, user, "egg", "2", 1)
    learned = cook(client, db, "omelette")["learned"]
    assert learned[Feature.EXPIRING] > 0


def test_choosing_expiring_food_over_a_ready_meal_lowers_pantry(client, db, user, ingredients):
    # Rice and beans are at home: rice_and_beans is ready to cook and cheesy_rice half covered.
    # The user cooks the omelette instead, to use up eggs expiring tomorrow, though it needs shopping.
    stock(db, user, "rice", "1000", 300)
    stock(db, user, "beans", "1000", 300)
    stock(db, user, "egg", "12", 1)
    learned = cook(client, db, "omelette")["learned"]

    assert learned[Feature.EXPIRING] > 0
    assert learned[Feature.PANTRY] < 0  # compared with what they could have made, not every recipe
    assert learned[Feature.MISSING] < 0  # they were willing to shop


def test_with_nothing_makeable_the_cook_still_teaches(client, db, user, ingredients):
    # Only eggs at home: no other recipe is half covered, so all of them are compared with.
    stock(db, user, "egg", "12", 1)
    learned = cook(client, db, "omelette")["learned"]
    assert learned[Feature.EXPIRING] > 0


def test_repeated_cooks_keep_moving_the_weight(client, db, user, omelette_pantry):
    first = cook(client, db, "omelette")["learned"][Feature.EXPIRING]
    after_one = get_feature_weights(db, user.id)[Feature.EXPIRING]
    cook(client, db, "omelette")
    after_two = get_feature_weights(db, user.id)[Feature.EXPIRING]

    assert first > 0
    assert after_two > after_one
    assert len(db.scalars(select(CookHistory).where(CookHistory.user_id == user.id)).all()) == 2


def test_learning_is_per_user(client, db, user, omelette_pantry):
    cook(client, db, "omelette")
    other = make_user(db)
    assert stored_weights(db, other) == {}
    assert get_feature_weights(db, other.id) == DEFAULT_FEATURE_WEIGHTS


def test_reset_clears_learned_weights_but_keeps_history(client, db, user, omelette_pantry):
    cook(client, db, "omelette")
    assert client.delete("/api/me/preferences/feature-weights").status_code == 204

    assert get_feature_weights(db, user.id) == DEFAULT_FEATURE_WEIGHTS
    assert len(db.scalars(select(CookHistory).where(CookHistory.user_id == user.id)).all()) == 1


def test_unknown_recipe_records_nothing(client, db, user):
    r = client.post("/api/me/recipes/00000000-0000-0000-0000-000000000000/cook", json={"servings": 1})
    assert r.status_code == 404
    assert db.scalars(select(CookHistory).where(CookHistory.user_id == user.id)).all() == []
    assert stored_weights(db, user) == {}


def test_weight_back_at_its_default_loses_its_row(db, user):
    raised = DEFAULT_FEATURE_WEIGHTS | {Feature.EXPIRING: 2.0, Feature.COST: 0.5}
    save_feature_weights(db, user.id, raised)
    assert stored_weights(db, user) == {"expiring": 2.0, "cost": 0.5}

    save_feature_weights(db, user.id, raised | {Feature.EXPIRING: DEFAULT_FEATURE_WEIGHTS[Feature.EXPIRING]})
    assert stored_weights(db, user) == {"cost": 0.5}


# --- A low rating undoes the latest cook -------------------------------------


def rate(client, db, slug, stars):
    r = client.put(f"/api/me/recipes/{recipe_id(db, slug)}/rating", json={"rating": stars})
    assert r.status_code == 200, r.text


def history(db, user):
    return db.scalars(
        select(CookHistory).where(CookHistory.user_id == user.id).order_by(CookHistory.cooked_at)
    ).all()


@pytest.mark.parametrize("stars", [1, 2])
def test_low_rating_undoes_the_cook(client, db, user, omelette_pantry, stars):
    cook(client, db, "omelette")
    rate(client, db, "omelette", stars)

    assert get_feature_weights(db, user.id) == pytest.approx(DEFAULT_FEATURE_WEIGHTS)
    assert stored_weights(db, user) == {}
    [entry] = history(db, user)
    assert entry.reverted is True


@pytest.mark.parametrize("stars", [3, 4, 5])
def test_ok_rating_keeps_what_was_learned(client, db, user, omelette_pantry, stars):
    cook(client, db, "omelette")
    learned = get_feature_weights(db, user.id)
    rate(client, db, "omelette", stars)

    assert get_feature_weights(db, user.id) == learned
    assert history(db, user)[0].reverted is False


def test_only_the_latest_cook_is_undone(client, db, user, omelette_pantry):
    cook(client, db, "omelette")
    after_first = get_feature_weights(db, user.id)
    cook(client, db, "omelette")
    rate(client, db, "omelette", 1)

    assert get_feature_weights(db, user.id) == pytest.approx(after_first)
    assert [e.reverted for e in history(db, user)] == [False, True]


def test_rating_low_again_does_not_undo_twice(client, db, user, omelette_pantry):
    cook(client, db, "omelette")
    cook(client, db, "omelette")
    rate(client, db, "omelette", 1)
    after_undo = get_feature_weights(db, user.id)
    rate(client, db, "omelette", 2)

    assert get_feature_weights(db, user.id) == after_undo
    assert [e.reverted for e in history(db, user)] == [False, True]


def test_rating_high_after_an_undo_does_not_redo_it(client, db, user, omelette_pantry):
    cook(client, db, "omelette")
    rate(client, db, "omelette", 1)
    rate(client, db, "omelette", 5)

    assert get_feature_weights(db, user.id) == pytest.approx(DEFAULT_FEATURE_WEIGHTS)


def test_cooking_again_after_an_undo_can_be_undone_too(client, db, user, omelette_pantry):
    cook(client, db, "omelette")
    rate(client, db, "omelette", 1)
    cook(client, db, "omelette")
    assert stored_weights(db, user) != {}
    rate(client, db, "omelette", 1)

    assert get_feature_weights(db, user.id) == pytest.approx(DEFAULT_FEATURE_WEIGHTS)
    assert [e.reverted for e in history(db, user)] == [True, True]


def test_low_rating_of_another_recipe_keeps_this_cook(client, db, user, omelette_pantry):
    cook(client, db, "omelette")
    learned = get_feature_weights(db, user.id)
    rate(client, db, "lentil_soup", 1)

    assert get_feature_weights(db, user.id) == learned
    assert history(db, user)[0].reverted is False


def test_low_rating_without_a_cook_changes_no_weights(client, db, user):
    rate(client, db, "omelette", 1)
    assert stored_weights(db, user) == {}


def test_learning_carries_on_from_a_hand_set_weight(client, db, user, omelette_pantry):
    assert client.put("/api/me/preferences/feature-weights/expiring", json={"weight": 2.5}).status_code == 200
    learned = cook(client, db, "omelette")["learned"]
    assert get_feature_weights(db, user.id)[Feature.EXPIRING] == pytest.approx(2.5 + learned[Feature.EXPIRING])
