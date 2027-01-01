"""Ranking in GET /api/recipes/recommendations, through the pure _rank helper the endpoint uses.

The score math itself is covered in test_scoring.py; here we check that _rank turns recipes and
pantry stock into a diet-filtered, score-ordered list with the per-factor breakdown attached.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from app.models import DietaryRestriction, Feature, Ingredient, Recipe, RecipeIngredient, RecipeTag
from app.recipes.pantry_match import PantryStock
from app.recipes.units import Unit
from app.recommendations.features import UserContext
from app.recommendations.scoring import Ratings
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS, UNPRICED_COST
from app.routers.recipes import _rank

TODAY = date(2026, 11, 30)
UNRATED = Ratings(average=None, count=0, mine=None)


def ingredient(slug, contains=(), is_staple=False):
    return Ingredient(
        id=uuid.uuid4(),
        slug=slug,
        name={"en": slug},
        default_unit="pcs",
        contains=list(contains),
        is_staple=is_staple,
    )


def recipe(slug, *ingredients, tags=()):
    """Each ingredient is needed as 1 pcs."""
    return Recipe(
        id=uuid.uuid4(),
        slug=slug,
        title={"en": slug},
        steps={"en": []},
        servings=1,
        total_minutes=1,
        image_url=None,
        tags=[RecipeTag(tag=t) for t in tags],
        ingredients=[
            RecipeIngredient(position=i, ingredient=ing, ingredient_id=ing.id, quantity=D(1), unit="pcs")
            for i, ing in enumerate(ingredients)
        ],
    )


def stock_for(ing, quantity="5", days=None):
    """A pantry item linked to `ing`; `days` is how far off its expiry is (None: no expiry)."""
    expiry = None if days is None else TODAY + timedelta(days=days)
    return PantryStock(ing.id, D(quantity), Unit.PCS, expiry)


def rank(recipes, stock, *, ratings=UNRATED, restrictions=(), tag_weights=None, prices=None, limit=20):
    ctx = UserContext(
        stock=stock,
        restrictions={DietaryRestriction(r) for r in restrictions},
        tag_weights=tag_weights or {},
        prices=prices or {},
        today=TODAY,
    )
    return _rank(recipes, {r.id: ratings for r in recipes}, ctx, DEFAULT_FEATURE_WEIGHTS, "en", limit)


def test_higher_scoring_recipes_come_first():
    have = ingredient("have")
    expiring = ingredient("expiring")
    missing = ingredient("missing")
    stock = [stock_for(have), stock_for(expiring, days=1)]

    plain = recipe("plain", have)
    uses_expiring = recipe("uses_expiring", expiring)
    needs_shopping = recipe("needs_shopping", missing)

    # Pass them out of order to prove the result is sorted, not just echoed back.
    result = rank([needs_shopping, plain, uses_expiring], stock)

    assert [r.slug for r in result] == ["uses_expiring", "plain", "needs_shopping"]
    assert result[0].score.total > result[1].score.total > result[2].score.total


def test_recipes_that_break_the_diet_are_dropped():
    gluten = ingredient("bread", contains=["gluten"])
    plain = ingredient("rice")
    pasta = recipe("pasta", gluten)
    bowl = recipe("rice_bowl", plain)

    result = rank([pasta, bowl], stock=[], restrictions={"gluten_free"})

    assert [r.slug for r in result] == ["rice_bowl"]


def test_limit_caps_the_number_returned():
    recipes = [recipe(f"r{i}", ingredient(f"i{i}")) for i in range(5)]
    assert len(rank(recipes, stock=[], limit=3)) == 3


def test_score_breakdown_is_attached_for_every_factor():
    only = ingredient("egg")
    [rec] = rank([recipe("omelette", only)], stock=[stock_for(only)])

    assert set(rec.score.contributions) == set(Feature)
    assert rec.score.total == sum(rec.score.contributions.values())


def test_a_liked_tag_raises_the_score():
    ing = ingredient("tomato")
    [plain] = rank([recipe("plain", ing)], stock=[stock_for(ing)])
    [liked] = rank([recipe("liked", ing, tags=["italian"])], stock=[stock_for(ing)], tag_weights={"italian": 1.0})

    assert liked.score.total > plain.score.total
    assert liked.score.contributions[Feature.LIKES] > plain.score.contributions[Feature.LIKES]


def test_a_cheaper_recipe_outranks_a_pricier_one():
    cheap_ing = ingredient("cheap")
    pricey_ing = ingredient("pricey")
    # Neither is in the pantry, so both must be bought; only the price differs.
    prices = {cheap_ing.id: (D("1.00"), Unit.PCS), pricey_ing.id: (D("50.00"), Unit.PCS)}

    [cheap] = rank([recipe("cheap", cheap_ing)], stock=[], prices=prices)
    [pricey] = rank([recipe("pricey", pricey_ing)], stock=[], prices=prices)

    assert cheap.score.total > pricey.score.total
    # Cost is a negative factor, so the pricier recipe's cost contribution is more negative.
    assert cheap.score.contributions[Feature.COST] > pricey.score.contributions[Feature.COST]
    # The estimated shopping cost is surfaced for the UI.
    assert cheap.estimated_cost == 1.0
    assert pricey.estimated_cost == 50.0


def test_estimated_cost_is_zero_when_nothing_to_buy():
    ing = ingredient("have")
    prices = {ing.id: (D("5.00"), Unit.PCS)}
    [rec] = rank([recipe("r", ing)], stock=[stock_for(ing)], prices=prices)
    assert rec.estimated_cost == 0


def test_unknown_cost_is_not_free():
    ing, other = ingredient("unpriced"), ingredient("other")
    [rec] = rank([recipe("r", ing)], stock=[], prices={other.id: (D("5.00"), Unit.PCS)})
    assert rec.score.contributions[Feature.COST] < 0
    assert rec.estimated_cost is None  # shown as N/A, not as free


def test_cost_is_not_scored_when_no_prices_are_loaded():
    ing = ingredient("unpriced")
    [rec] = rank([recipe("r", ing)], stock=[], prices={})
    assert rec.score.contributions[Feature.COST] == 0
    assert rec.estimated_cost is None  # still N/A for the user


def test_a_missing_price_is_no_advantage():
    priced, typical, unpriced = ingredient("priced"), ingredient("typical"), ingredient("unpriced")
    prices = {priced.id: (D("2.00"), Unit.PCS), typical.id: (D(str(UNPRICED_COST)), Unit.PCS)}
    known, unknown = recipe("known", priced, typical), recipe("unknown", priced, unpriced)
    totals = {r.slug: r.score.total for r in rank([known, unknown], stock=[], prices=prices)}
    assert totals["unknown"] == pytest.approx(totals["known"])

    cheap = {**prices, typical.id: (D("1.00"), Unit.PCS)}
    assert [r.slug for r in rank([unknown, known], stock=[], prices=cheap)] == ["known", "unknown"]


def test_empty_when_no_recipes():
    assert rank([], stock=[]) == []
