import json
from dataclasses import FrozenInstanceError
from decimal import Decimal as D
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app.models import DietaryRestriction as R
from app.recipes.diet import FORBIDDEN
from app.recipes.swaps import (
    IngredientInfo,
    RecipeLine,
    breaking_restrictions,
    load_swap_rules,
    substitute_fits_diet,
    suggest_swaps,
    swap_amount,
)
from app.recipes.units import Unit, Weights, unit_kind
from app.seed.schema import IngredientSeed, IngredientSwapsSeed, SwapSeed

DATA = Path(__file__).resolve().parent.parent / "app" / "seed" / "data"
SEED_INGREDIENTS = {
    i.slug: i
    for i in TypeAdapter(list[IngredientSeed]).validate_python(
        json.loads((DATA / "ingredients.json").read_text(encoding="utf-8"))
    )
}
# Every ingredient in the seed file, the way the router will pass them.
INGREDIENTS = {
    slug: IngredientInfo(slug, frozenset(i.contains), i.default_unit) for slug, i in SEED_INGREDIENTS.items()
}


def line(slug, quantity="1", unit=None, optional=False):
    info = INGREDIENTS[slug]
    return RecipeLine(
        slug,
        info.contains,
        D(quantity) if quantity else None,
        (unit or info.default_unit) if quantity else None,
        optional,
    )


def swap(**fields):
    return SwapSeed.model_validate(fields)


def options(plan, slug):
    return [o.slug for o in next(i for i in plan.ingredients if i.slug == slug).options]


# ---------- Loading the rules ----------


def test_loads_the_real_file():
    rules = load_swap_rules()
    assert "egg" in rules and "milk" in rules
    assert rules["milk"][0].with_ == "soy_milk"  # in file order, best first


def test_every_slug_in_the_rules_is_a_known_ingredient():
    for original, swaps in load_swap_rules().items():
        assert original in SEED_INGREDIENTS, original
        for s in swaps:
            assert s.with_ in SEED_INGREDIENTS, f"{original} -> {s.with_}"


def test_every_swap_helps_some_diet():
    for original, swaps in load_swap_rules().items():
        before = set(SEED_INGREDIENTS[original].contains)
        for s in swaps:
            after = set(SEED_INGREDIENTS[s.with_].contains)
            assert any(before & bad and not after & bad for bad in FORBIDDEN.values()), f"{original} -> {s.with_}"


def test_unit_changes_match_the_ingredients_units():
    for original, swaps in load_swap_rules().items():
        for s in swaps:
            if s.per is not None:
                assert unit_kind(s.per.unit) == unit_kind(SEED_INGREDIENTS[original].default_unit)
                assert unit_kind(s.use.unit) == unit_kind(SEED_INGREDIENTS[s.with_].default_unit)


def test_every_restricted_recipe_ingredient_has_a_swap():
    recipes = json.loads((DATA / "recipes.json").read_text(encoding="utf-8"))
    used = {i["slug"] for r in recipes for i in r["ingredients"]}
    rules = load_swap_rules()
    missing = sorted(s for s in used if SEED_INGREDIENTS[s].contains and s not in rules)
    assert missing == []


def test_rejects_a_broken_file(tmp_path):
    bad = tmp_path / "swaps.json"
    bad.write_text(json.dumps([{"ingredient": "milk", "swaps": [{"with": "milk"}]}]))
    with pytest.raises(ValidationError):
        load_swap_rules(bad)


@pytest.mark.parametrize(
    "fields",
    [
        {"with": "x", "per": {"quantity": "1", "unit": "pcs"}},  # per without use
        {"with": "x", "ratio": "2", "per": {"quantity": "1", "unit": "pcs"}, "use": {"quantity": "7", "unit": "g"}},
        {"with": "x", "ratio": "0"},
        {"with": "x", "note": {"en": "Only English"}},
        {"with": "x", "colour": "green"},  # unknown field
    ],
)
def test_swap_rule_validation(fields):
    with pytest.raises(ValidationError):
        swap(**fields)


def test_same_swap_twice_is_rejected():
    with pytest.raises(ValidationError):
        IngredientSwapsSeed.model_validate({"ingredient": "milk", "swaps": [{"with": "soy_milk"}, {"with": "soy_milk"}]})


# ---------- Finding what breaks the diet ----------


def test_ingredient_that_breaks_a_restriction():
    recipe = [line("egg"), line("onion")]
    assert breaking_restrictions(recipe[0], recipe, [R.VEGAN]) == {R.VEGAN}
    assert breaking_restrictions(recipe[1], recipe, [R.VEGAN]) == set()


def test_one_ingredient_can_break_several():
    recipe = [line("milk")]
    assert breaking_restrictions(recipe[0], recipe, [R.VEGAN, R.DAIRY_FREE, R.GLUTEN_FREE]) == {R.VEGAN, R.DAIRY_FREE}


def test_kosher_meat_with_dairy_counts_both():
    recipe = [line("ground_beef", "500", Unit.G), line("cheddar", "80", Unit.G), line("onion")]
    assert breaking_restrictions(recipe[0], recipe, [R.KOSHER]) == {R.KOSHER}
    assert breaking_restrictions(recipe[1], recipe, [R.KOSHER]) == {R.KOSHER}
    assert breaking_restrictions(recipe[2], recipe, [R.KOSHER]) == set()


def test_kosher_meat_alone_is_fine():
    recipe = [line("ground_beef", "500", Unit.G)]
    assert breaking_restrictions(recipe[0], recipe, [R.KOSHER]) == set()


# ---------- Does the substitute fit ----------


def test_substitute_must_fit_every_restriction():
    oat_milk = INGREDIENTS["oat_milk"]  # contains gluten
    assert substitute_fits_diet(oat_milk, [R.VEGAN])
    assert not substitute_fits_diet(oat_milk, [R.VEGAN, R.GLUTEN_FREE])


def test_options_are_filtered_by_the_whole_diet():
    recipe = [line("milk", "200", Unit.ML)]
    assert options(suggest_swaps(recipe, [R.VEGAN], INGREDIENTS), "milk") == [
        "soy_milk", "oat_milk", "almond_milk", "coconut_milk"
    ]
    assert options(suggest_swaps(recipe, [R.VEGAN, R.GLUTEN_FREE], INGREDIENTS), "milk") == [
        "soy_milk", "almond_milk", "coconut_milk"
    ]
    assert options(suggest_swaps(recipe, [R.VEGAN, R.GLUTEN_FREE, R.NUT_FREE], INGREDIENTS), "milk") == [
        "soy_milk", "coconut_milk"
    ]


# ---------- Amounts ----------


def test_same_amount_by_default():
    assert swap_amount(line("milk", "200", Unit.ML), swap(with_="soy_milk")) == (D(200), Unit.ML)


def test_amount_keeps_the_recipes_unit():
    assert swap_amount(line("milk", "1", Unit.CUP), swap(with_="soy_milk")) == (D(1), Unit.CUP)


def test_ratio():
    rule = swap(with_="nutritional_yeast", ratio="0.5")
    assert swap_amount(line("parmesan", "40", Unit.G), rule) == (D(20), Unit.G)


def test_per_and_use_change_the_unit():
    rule = swap(with_="ground_flaxseed", per={"quantity": "1", "unit": "pcs"}, use={"quantity": "7", "unit": "g"})
    assert swap_amount(line("egg", "3", Unit.PCS), rule) == (D(21), Unit.G)


def test_per_and_use_convert_the_recipes_unit_first():
    # 1 g butter -> 0.8 ml oil; the recipe has 0.08 kg = 80 g.
    rule = swap(with_="vegetable_oil", per={"quantity": "1", "unit": "g"}, use={"quantity": "0.8", "unit": "ml"})
    assert swap_amount(line("butter", "0.08", Unit.KG), rule) == (D(64), Unit.ML)


def test_amount_that_cant_be_worked_out():
    # Butter written in tbsp, but the rule is per gram: skip rather than guess.
    rule = swap(with_="vegetable_oil", per={"quantity": "1", "unit": "g"}, use={"quantity": "0.8", "unit": "ml"})
    assert swap_amount(line("butter", "2", Unit.TBSP), rule) is None


def test_to_taste_stays_to_taste():
    assert swap_amount(line("honey", quantity=None), swap(with_="maple_syrup")) == (None, None)


def test_amount_is_rounded():
    rule = swap(with_="x", ratio="0.333")
    assert swap_amount(line("milk", "10", Unit.ML), rule) == (D("3.330"), Unit.ML)


def test_option_with_unknown_amount_is_left_out():
    recipe = [line("butter", "2", Unit.TBSP)]  # only plant_butter keeps the unit
    assert options(suggest_swaps(recipe, [R.VEGAN], INGREDIENTS), "butter") == ["plant_butter"]


# ---------- The whole recipe ----------


def test_vegan_cheese_omelette():
    recipe = [line("egg", "3", Unit.PCS), line("cheddar", "40", Unit.G), line("butter", "10", Unit.G), line("onion")]
    plan = suggest_swaps(recipe, [R.VEGAN], INGREDIENTS)
    assert [i.slug for i in plan.ingredients] == ["egg", "cheddar", "butter"]
    egg = plan.ingredients[0]
    assert egg.breaks == {R.VEGAN}
    assert (egg.options[0].slug, egg.options[0].quantity, egg.options[0].unit) == ("ground_flaxseed", D(21), Unit.G)
    assert egg.options[0].note["he"].startswith("לאפייה")
    assert plan.fits_with_swaps


def test_recipe_that_already_fits_needs_nothing():
    plan = suggest_swaps([line("onion"), line("tomato")], [R.VEGAN], INGREDIENTS)
    assert plan.ingredients == () and plan.fits_with_swaps


def test_no_restrictions_needs_nothing():
    plan = suggest_swaps([line("egg"), line("ground_beef", "500", Unit.G)], [], INGREDIENTS)
    assert plan.ingredients == () and plan.fits_with_swaps


def test_ingredient_with_no_fitting_swap_is_still_reported():
    rules = {"egg": (swap(with_="tofu"),)}
    recipe = [line("egg"), line("honey", "1", Unit.TBSP)]  # no rule for honey here
    plan = suggest_swaps(recipe, [R.VEGAN], INGREDIENTS, rules)
    assert options(plan, "honey") == []
    assert plan.still_broken == {R.VEGAN}
    assert not plan.fits_with_swaps


def test_swap_that_fits_alone_is_checked_again_for_kosher():
    # Beef chili with cheese: swapping the cheese for plant cheese makes it kosher.
    recipe = [line("ground_beef", "500", Unit.G), line("cheddar", "80", Unit.G)]
    plan = suggest_swaps(recipe, [R.KOSHER], INGREDIENTS)
    assert options(plan, "cheddar") == ["plant_cheese"]
    assert plan.fits_with_swaps


def test_optional_ingredient_the_diet_leaves_out_needs_no_swap():
    recipe = [line("banana"), line("walnuts", "60", Unit.G, optional=True)]
    plan = suggest_swaps(recipe, [R.NUT_FREE], INGREDIENTS)
    assert plan.ingredients == () and plan.fits_with_swaps


def test_optional_ingredient_counts_for_vegan():
    # Vegan isn't met by leaving things out (diet.py), so optional cheese still needs a swap.
    recipe = [line("canned_black_beans", "400", Unit.G), line("cheddar", "80", Unit.G, optional=True)]
    plan = suggest_swaps(recipe, [R.VEGAN], INGREDIENTS)
    assert options(plan, "cheddar") == ["plant_cheese"]


def test_substitute_unknown_to_ingredients_is_skipped():
    rules = {"egg": (swap(with_="unicorn_egg"), swap(with_="tofu"))}
    plan = suggest_swaps([line("egg")], [R.VEGAN], INGREDIENTS, rules)
    assert options(plan, "egg") == ["tofu"]


def test_users_choice_is_checked_again():
    # Vegan + gluten-free milk: soy milk fits; a choice of oat milk isn't offered, so it's ignored.
    recipe = [line("milk", "200", Unit.ML)]
    plan = suggest_swaps(recipe, [R.VEGAN, R.GLUTEN_FREE], INGREDIENTS, choices={"milk": "oat_milk"})
    assert plan.fits_with_swaps


def test_choice_that_isnt_offered_is_ignored():
    rules = {"egg": (swap(with_="tofu"), swap(with_="honey"))}  # honey isn't vegan: filtered out
    plan = suggest_swaps([line("egg")], [R.VEGAN], INGREDIENTS, rules, choices={"egg": "honey"})
    assert options(plan, "egg") == ["tofu"]
    assert plan.fits_with_swaps  # tofu is used instead


def test_choice_changes_the_result():
    # Kosher beef chili. Feta is fine on its own, so it's offered for the cheddar, but with the
    # beef it's still meat with dairy: only checking the whole recipe again shows that.
    rules = {"cheddar": (swap(with_="plant_cheese"), swap(with_="feta"))}
    recipe = [line("ground_beef", "500", Unit.G), line("cheddar", "80", Unit.G)]
    assert suggest_swaps(recipe, [R.KOSHER], INGREDIENTS, rules).fits_with_swaps
    plan = suggest_swaps(recipe, [R.KOSHER], INGREDIENTS, rules, choices={"cheddar": "feta"})
    assert plan.still_broken == {R.KOSHER}


def test_choice_of_a_later_option_is_used():
    rules = {"milk": (swap(with_="soy_milk"), swap(with_="oat_milk"))}
    # Gluten-free alone: milk is fine, nothing to swap.
    assert suggest_swaps([line("milk")], [R.GLUTEN_FREE], INGREDIENTS, rules).ingredients == ()
    # Vegan: both offered; choosing oat milk still fits vegan.
    plan = suggest_swaps([line("milk")], [R.VEGAN], INGREDIENTS, rules, choices={"milk": "oat_milk"})
    assert options(plan, "milk") == ["soy_milk", "oat_milk"] and plan.fits_with_swaps


# ---------- Nothing is changed ----------


def test_recipe_is_not_changed():
    recipe = [line("milk", "200", Unit.ML), line("egg", "2", Unit.PCS)]
    before = list(recipe)
    suggest_swaps(recipe, [R.VEGAN], INGREDIENTS)
    assert recipe == before


def test_result_is_read_only():
    plan = suggest_swaps([line("egg")], [R.VEGAN], INGREDIENTS)
    with pytest.raises(FrozenInstanceError):
        plan.ingredients[0].options[0].quantity = D(99)  # type: ignore[misc]



def test_per_and_use_convert_across_kinds_with_the_ingredients_weight():
    # Butter written in tbsp; a level tsp of butter weighs 4.7 g, so 2 tbsp = 28.2 g -> 22.56 ml oil.
    rule = swap(with_="vegetable_oil", per={"quantity": "1", "unit": "g"}, use={"quantity": "0.8", "unit": "ml"})
    butter = RecipeLine("butter", INGREDIENTS["butter"].contains, D("2"), Unit.TBSP, False, Weights(tsp_grams=D("4.7")))
    assert swap_amount(butter, rule) == (D("22.56"), Unit.ML)
