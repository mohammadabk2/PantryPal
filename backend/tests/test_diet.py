import pytest

from app.models import Contains as C
from app.models import DietaryRestriction as R
from app.recipes.diet import FORBIDDEN, broken_restrictions, fits, recipe_contains


def test_every_restriction_has_a_rule():
    assert set(FORBIDDEN) == set(R)


def test_recipe_contains_merges_and_ignores_unknown_values():
    assert recipe_contains([["dairy"], [], ["gluten", "dairy"], ["no_longer_exists"]]) == {C.DAIRY, C.GLUTEN}


def test_plain_vegetables_fit_everything():
    assert fits(set(), list(R))


@pytest.mark.parametrize(
    ("restriction", "contains", "ok"),
    [
        (R.VEGETARIAN, {C.DAIRY, C.EGG, C.HONEY}, True),
        (R.VEGETARIAN, {C.FISH}, False),
        (R.VEGETARIAN, {C.POULTRY}, False),
        (R.VEGAN, {C.GLUTEN, C.NUTS}, True),
        (R.VEGAN, {C.EGG}, False),
        (R.VEGAN, {C.HONEY}, False),
        (R.VEGAN, {C.DAIRY}, False),
        (R.GLUTEN_FREE, {C.DAIRY}, True),
        (R.GLUTEN_FREE, {C.GLUTEN}, False),
        (R.DAIRY_FREE, {C.EGG}, True),
        (R.DAIRY_FREE, {C.DAIRY}, False),
        (R.NUT_FREE, {C.GLUTEN}, True),
        (R.NUT_FREE, {C.NUTS}, False),
        (R.HALAL, {C.MEAT, C.DAIRY}, True),
        (R.HALAL, {C.PORK}, False),
        (R.HALAL, {C.ALCOHOL}, False),
        (R.KOSHER, {C.MEAT}, True),
        (R.KOSHER, {C.FISH, C.DAIRY}, True),
        (R.KOSHER, {C.PORK}, False),
        (R.KOSHER, {C.SHELLFISH}, False),
        (R.KOSHER, {C.MEAT, C.DAIRY}, False),
        (R.KOSHER, {C.POULTRY, C.DAIRY}, False),
    ],
)
def test_single_restriction(restriction, contains, ok):
    assert fits(contains, [restriction]) is ok


def test_reports_every_broken_restriction():
    assert broken_restrictions({C.POULTRY, C.DAIRY}, [R.VEGETARIAN, R.KOSHER, R.HALAL]) == {R.VEGETARIAN, R.KOSHER}
