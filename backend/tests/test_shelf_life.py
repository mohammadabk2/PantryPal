"""Estimating when fresh food is gone (app/recipes/shelf_life.py). No database needed."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.recipes.shelf_life import MIN_USE_DAYS, Estimate, Review, estimate, review
from app.recipes.units import Unit
from app.seed.__main__ import load
from app.seed.schema import IngredientSeed

TODAY = date(2026, 12, 29)


def day(n: int) -> date:
    return TODAY + timedelta(days=n)


def food(**fields):
    defaults = dict(default_unit="ml", piece_grams=None, tsp_grams=None, shelf_life_days=7, weekly_use=Decimal(2000))
    return SimpleNamespace(**{**defaults, **fields})


def test_used_up_before_it_spoils():
    # 1 l at 2 l a week: 3.5 days, rounded up.
    assert estimate(food(), Decimal(1), Unit.L, TODAY) == Estimate(spoils_on=day(7), clear_by=day(4))


def test_spoils_before_it_is_used_up():
    assert estimate(food(), Decimal(5), Unit.L, TODAY) == Estimate(spoils_on=day(7), clear_by=day(7))


def test_small_amounts_get_a_few_days():
    assert estimate(food(), Decimal(1), Unit.ML, TODAY).clear_by == day(MIN_USE_DAYS)


def test_minimum_never_goes_past_the_spoil_date():
    assert estimate(food(shelf_life_days=2), Decimal(1), Unit.ML, TODAY).clear_by == day(2)


def test_pieces_through_the_piece_weight():
    onions = food(default_unit="pcs", piece_grams=Decimal(150), shelf_life_days=30, weekly_use=Decimal(5))
    # 1.5 kg = 10 onions = 2 weeks
    assert estimate(onions, Decimal("1.5"), Unit.KG, TODAY).clear_by == day(14)


def test_only_shelf_life_when_the_amount_cannot_be_compared_or_use_is_unknown():
    assert estimate(food(), Decimal(1), Unit.PCS, TODAY).clear_by == day(7)
    assert estimate(food(weekly_use=None), Decimal(1), Unit.ML, TODAY).clear_by == day(7)


def test_huge_amount_does_not_overflow():
    assert estimate(food(), Decimal("9999999.999"), Unit.KG, TODAY).clear_by == day(7)
    assert estimate(food(weekly_use=Decimal("0.001")), Decimal("9999999.999"), Unit.L, TODAY).clear_by == day(7)


def test_no_estimate_for_long_lasting_or_unlinked_food():
    assert estimate(food(shelf_life_days=None), Decimal(1), Unit.L, TODAY) is None
    assert estimate(None, Decimal(1), Unit.L, TODAY) is None


def test_review_starts_the_day_after_clear_by():
    assert review(day(3), day(0), TODAY) is None
    assert review(day(3), day(-1), TODAY) is Review.FINISHED
    assert review(day(-1), day(-1), TODAY) is Review.EXPIRED
    assert review(day(-5), day(-1), TODAY) is Review.EXPIRED  # kept longer, now past that too
    assert review(None, None, TODAY) is None


def test_seed_covers_fresh_food_only():
    seeds = {s.slug: s for s in load("ingredients.json", IngredientSeed)}
    for slug in ("milk", "egg", "chicken_breast", "ground_beef", "salmon_fillet", "tomato", "banana"):
        assert seeds[slug].shelf_life_days and seeds[slug].weekly_use, slug
    for slug in ("salt", "flour", "white_rice", "canned_tomatoes", "frozen_peas"):
        assert seeds[slug].shelf_life_days is None, slug
