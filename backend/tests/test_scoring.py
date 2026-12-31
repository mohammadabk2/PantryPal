from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from app.models import Feature
from app.recipes.pantry_match import Match, Status
from app.recipes.units import Unit, Weights
from app.recommendations.scoring import (
    Ratings,
    RecipeItem,
    cost_value,
    full_shopping_cost,
    expiring_value,
    feature_values,
    item_buy_cost,
    likes_value,
    missing_value,
    pantry_value,
    ranking_cost,
    rating_value,
    score,
    shopping_cost,
)
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS, MAX_COST, UNPRICED_COST

TODAY = date(2026, 11, 30)
UNRATED = Ratings(average=None, count=0, mine=None)


def item(status=Status.HAVE, quantity="4", missing=None, days=None, optional=False, buy_cost=None):
    expires_on = None if days is None else TODAY + timedelta(days=days)
    missing = None if missing is None else D(missing)
    return RecipeItem(D(quantity) if quantity else None, optional, Match(status, missing, expires_on), buy_cost)


@pytest.mark.parametrize(
    "ingredient, value",
    [
        (item(Status.HAVE), 1),
        (item(Status.UNKNOWN), 0.5),
        (item(Status.NOT_ENOUGH, quantity="4", missing="1"), 0.75),
        (item(Status.MISSING), 0),
        (item(Status.MISSING, quantity=None), 0),
    ],
)
def test_pantry_single_ingredient(ingredient, value):
    assert pantry_value([ingredient]) == pytest.approx(value)


def test_pantry_is_the_share_of_required_ingredients():
    assert pantry_value([item(), item(), item(Status.MISSING), item(Status.UNKNOWN)]) == pytest.approx(0.625)


def test_staples_and_optional_ingredients_dont_count_as_required():
    extras = [item(Status.STAPLE), item(Status.MISSING, optional=True)]
    assert pantry_value([item(Status.MISSING), *extras]) == 0
    assert missing_value([item(Status.MISSING), *extras]) == pytest.approx(0.2)


def test_nothing_required():
    assert pantry_value([]) == 1
    assert pantry_value([item(Status.STAPLE)]) == 1
    assert missing_value([]) == 0


@pytest.mark.parametrize("days, value", [(0, 1), (1, 6 / 7), (5, 2 / 7), (7, 0), (30, 0), (None, 0)])
def test_expiring_urgency(days, value):
    assert expiring_value([item(days=days)], TODAY) == pytest.approx(value)


def test_expiring_adds_up_and_is_capped():
    assert expiring_value([item(days=5), item(days=5)], TODAY) == pytest.approx(4 / 7)
    assert expiring_value([item(days=0), item(days=5)], TODAY) == 1
    assert expiring_value([], TODAY) == 0


def test_expiring_counts_optional_ingredients_and_staples():
    assert expiring_value([item(days=0, optional=True)], TODAY) == 1
    assert expiring_value([item(Status.STAPLE, days=0)], TODAY) == 1


@pytest.mark.parametrize(
    "tags, weights, value",
    [
        ([], {"italian": 1.0}, 0.5),
        (["italian"], {}, 0.5),
        (["italian"], {"italian": 1.0}, 1),
        (["italian"], {"italian": -1.0}, 0),
        (["italian", "quick"], {"italian": 1.0}, 0.75),
        (["italian", "quick"], {"italian": 1.0, "quick": -1.0}, 0.5),
    ],
)
def test_likes(tags, weights, value):
    assert likes_value(tags, weights) == pytest.approx(value)


@pytest.mark.parametrize(
    "ratings, value",
    [
        (UNRATED, 0.5),
        (Ratings(5.0, 10, mine=1), 0),
        (Ratings(1.0, 10, mine=5), 1),
        (Ratings(5.0, 5, mine=None), 0.75),
    ],
)
def test_rating(ratings, value):
    assert rating_value(ratings) == pytest.approx(value)


def test_one_five_star_rating_doesnt_beat_many_good_ones():
    assert rating_value(Ratings(5.0, 1, None)) < rating_value(Ratings(4.5, 50, None))


def test_missing_counts_what_to_buy_and_is_capped():
    assert missing_value([item(Status.MISSING), item(Status.NOT_ENOUGH, missing="1")]) == pytest.approx(0.4)
    assert missing_value([item(Status.UNKNOWN), item()]) == 0
    assert missing_value([item(Status.MISSING)] * 8) == 1


@pytest.mark.parametrize(
    "status, quantity, missing, recipe_unit, price_unit, expected",
    [
        (Status.MISSING, "2", None, Unit.PCS, Unit.PCS, 6.0),  # buy all 2, at 3.00 each
        (Status.NOT_ENOUGH, "4", "1", Unit.PCS, Unit.PCS, 3.0),  # buy only the 1 short
        (Status.HAVE, "2", None, Unit.PCS, Unit.PCS, 0.0),  # nothing to buy
        (Status.STAPLE, "2", None, Unit.PCS, Unit.PCS, 0.0),
        (Status.UNKNOWN, "2", None, Unit.PCS, Unit.PCS, 0.0),
        (Status.MISSING, "500", None, Unit.G, Unit.KG, 1.5),  # 500 g at 3.00/kg
        (Status.MISSING, "2", None, Unit.PCS, Unit.L, None),  # price per volume, recipe counts pieces
        (Status.MISSING, None, None, Unit.PCS, Unit.PCS, 0.0),  # "to taste": too little to matter
    ],
)
def test_item_buy_cost(status, quantity, missing, recipe_unit, price_unit, expected):
    quantity = D(quantity) if quantity else None
    m = Match(status, D(missing) if missing else None)
    cost = item_buy_cost(quantity, recipe_unit, m, D("3.00"), price_unit)
    if expected is None:
        assert cost is None
    else:
        assert cost == pytest.approx(expected)


def test_item_buy_cost_is_none_without_a_price():
    assert item_buy_cost(D(1), Unit.PCS, Match(Status.MISSING), None, None) is None


def test_cost_adds_up_priced_items_and_is_capped():
    assert cost_value([item(buy_cost=10.0), item(buy_cost=20.0)]) == pytest.approx(30 / MAX_COST)
    assert cost_value([item(buy_cost=MAX_COST + 100)]) == 1.0
    assert cost_value([]) == 0


@pytest.mark.parametrize("price, price_unit", [(None, None), (D("3.00"), Unit.KG)])
def test_to_taste_costs_nothing_even_without_a_price(price, price_unit):
    assert item_buy_cost(None, None, Match(Status.MISSING), price, price_unit) == 0


@pytest.mark.parametrize(
    "recipe_unit, quantity, price_unit, expected",
    [
        (Unit.G, "250", Unit.KG, 2.5),
        (Unit.KG, "0.25", Unit.KG, 2.5),
        (Unit.ML, "250", Unit.L, 2.5),
        (Unit.L, "0.25", Unit.L, 2.5),
        (Unit.CUP, "1", Unit.L, 2.4),
    ],
)
def test_units_are_converted_before_pricing(recipe_unit, quantity, price_unit, expected):
    cost = item_buy_cost(D(quantity), recipe_unit, Match(Status.MISSING), D("10.00"), price_unit)
    assert cost == pytest.approx(expected)


def test_cost_ignores_optional_items():
    assert cost_value([item(buy_cost=5.0, optional=True), item(buy_cost=None, optional=True)]) == 0


@pytest.mark.parametrize(
    "costs, expected",
    [
        ([None], UNPRICED_COST),  # nothing to compare with
        ([0.0, None], UNPRICED_COST),  # nor here: nothing is bought for a 0
        ([1.0, None], 1 + UNPRICED_COST),  # one cheap ingredient doesn't make the other cheap
        ([10.0, 30.0, None], 60.0),  # the average of the others
        ([10.0, 0.0, None, None], 30.0),
        ([10.0, 0.0], 10.0),
        ([], 0.0),
    ],
)
def test_ranking_guesses_the_cost_of_unpriced_ingredients(costs, expected):
    assert ranking_cost([item(Status.MISSING, buy_cost=c) for c in costs]) == pytest.approx(expected)


def test_ranking_guess_is_not_shown_to_the_user():
    items = [item(Status.MISSING, buy_cost=10.0), item(Status.MISSING, buy_cost=None)]
    assert ranking_cost(items) == 20.0
    assert full_shopping_cost(items) is None


def test_shopping_cost_sums_the_priced_required_items():
    assert shopping_cost([item(buy_cost=10.0), item(buy_cost=20.0)]) == pytest.approx(30.0)
    assert shopping_cost([item(buy_cost=None), item(buy_cost=5.0, optional=True)]) == 0
    assert shopping_cost([]) == 0


def test_full_shopping_cost_is_unknown_if_any_required_price_is():
    assert full_shopping_cost([item(buy_cost=10.0), item(buy_cost=0.0)]) == 10.0
    assert full_shopping_cost([item(buy_cost=10.0), item(buy_cost=None)]) is None
    assert full_shopping_cost([item(buy_cost=10.0), item(buy_cost=None, optional=True)]) == 10.0
    assert full_shopping_cost([]) == 0


@pytest.mark.parametrize("status", [Status.HAVE, Status.STAPLE, Status.UNKNOWN])
def test_no_price_is_needed_for_what_is_not_bought(status):
    assert item_buy_cost(D(1), Unit.PCS, Match(status), None, None) == 0


def test_score_combines_values_and_weights():
    values = dict.fromkeys(Feature, 1.0)
    result = score(values, DEFAULT_FEATURE_WEIGHTS)
    assert result.contributions[Feature.EXPIRING] == 1.5
    assert result.contributions[Feature.MISSING] == -0.5
    assert result.contributions[Feature.COST] == -0.3
    assert result.total == pytest.approx(1.0 + 1.5 + 1.0 + 0.8 - 0.5 - 0.3)


def test_every_feature_has_a_value_between_0_and_1():
    items = [item(Status.MISSING)] * 9 + [item(days=0)] * 9
    values = feature_values(items, ["quick"], Ratings(5.0, 9, None), {"quick": 1.0}, TODAY)
    assert set(values) == set(Feature)
    assert all(0 <= v <= 1 for v in values.values())


def test_recipe_that_uses_expiring_food_comes_first():
    def total(items):
        return score(feature_values(items, [], UNRATED, {}, TODAY), DEFAULT_FEATURE_WEIGHTS).total

    expiring, plain, missing = [item(days=1)], [item()], [item(Status.MISSING)]
    assert total(expiring) > total(plain) > total(missing)


def test_low_rating_lowers_the_score():
    def total(mine):
        values = feature_values([item()], [], Ratings(None, 0, mine), {}, TODAY)
        return score(values, DEFAULT_FEATURE_WEIGHTS).total

    assert total(1) < total(None) < total(5)



def test_item_buy_cost_uses_the_ingredients_weight():
    # 1 tsp of cumin (2.1 g) at 80.00 per kg costs 0.168; without the weight it can't be priced.
    m = Match(Status.MISSING)
    assert item_buy_cost(D("1"), Unit.TSP, m, D("80"), Unit.KG, Weights(tsp_grams=D("2.1"))) == pytest.approx(0.168)
    assert item_buy_cost(D("1"), Unit.TSP, m, D("80"), Unit.KG) is None
