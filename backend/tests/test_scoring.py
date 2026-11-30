from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from app.models import Feature
from app.recipes.pantry_match import Match, Status
from app.recommendations.scoring import (
    Ratings,
    RecipeItem,
    expiring_value,
    feature_values,
    likes_value,
    missing_value,
    pantry_value,
    rating_value,
    score,
)
from app.recommendations.weights import DEFAULT_FEATURE_WEIGHTS

TODAY = date(2026, 11, 30)
UNRATED = Ratings(average=None, count=0, mine=None)


def item(status=Status.HAVE, quantity="4", missing=None, days=None, optional=False):
    expires_on = None if days is None else TODAY + timedelta(days=days)
    missing = None if missing is None else D(missing)
    return RecipeItem(D(quantity) if quantity else None, optional, Match(status, missing, expires_on))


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
