import uuid
from datetime import date
from decimal import Decimal as D

import pytest

from app.recipes.cook_recipe import NotTaken, PantryChanges, PantryLot, Used, cook, fefo_order, scale
from app.recipes.units import Unit, Weights

EGG = uuid.uuid4()
FLOUR = uuid.uuid4()
MILK = uuid.uuid4()
SALT = uuid.uuid4()
TODAY = date(2026, 12, 12)


def lot(ingredient=EGG, quantity="6", unit=Unit.PCS, expires=None):
    return PantryLot(uuid.uuid4(), ingredient, D(quantity), unit, expires)


def used(ingredient=EGG, quantity="2", unit=Unit.PCS):
    return Used(ingredient, D(quantity) if quantity else None, unit if quantity else None)


def run(ingredients, lots, servings=4, recipe_servings=4):
    return cook(ingredients, lots, servings, recipe_servings, TODAY)


def test_scale():
    assert scale(D(200), 6, 4) == D(300)
    assert scale(D(3), 1, 4) == D("0.75")


def test_takes_what_the_recipe_needs():
    eggs = lot(quantity="6")
    assert run([used(quantity="2")], [eggs]) == PantryChanges({eggs.id: D(4)}, set())


def test_scales_to_servings():
    eggs = lot(quantity="6")
    # The recipe is for 4 and needs 2 eggs; 8 servings need 4.
    assert run([used(quantity="2")], [eggs], servings=8).updated == {eggs.id: D(2)}


def test_removes_an_item_that_runs_out():
    eggs = lot(quantity="2")
    assert run([used(quantity="2")], [eggs]) == PantryChanges({}, {eggs.id})


def test_pantry_short_takes_all_it_has_and_says_what_is_missing():
    eggs = lot(quantity="1")
    assert run([used(quantity="3")], [eggs]) == PantryChanges(
        {}, {eggs.id}, [NotTaken(EGG, D(2), Unit.PCS)]
    )


def test_converts_units():
    flour = lot(FLOUR, quantity="1", unit=Unit.KG)
    assert run([used(FLOUR, "250", Unit.G)], [flour]).updated == {flour.id: D("0.75")}


def test_soonest_expiring_first():
    later = lot(MILK, "1", Unit.L, expires=date(2026, 12, 20))
    sooner = lot(MILK, "1", Unit.L, expires=date(2026, 12, 14))
    no_date = lot(MILK, "1", Unit.L)
    changes = run([used(MILK, "1500", Unit.ML)], [no_date, later, sooner])
    assert changes == PantryChanges({later.id: D("0.5")}, {sooner.id})


def test_skips_expired_items():
    expired = lot(quantity="6", expires=date(2026, 12, 11))
    fresh = lot(quantity="6")
    assert run([used(quantity="2")], [expired, fresh]).updated == {fresh.id: D(4)}


def test_expiring_today_can_be_used():
    today = lot(quantity="6", expires=TODAY)
    assert run([used(quantity="2")], [today]).updated == {today.id: D(4)}


def test_skips_units_that_cant_be_compared():
    flour_bag = lot(FLOUR, "1", Unit.PCS)
    flour = lot(FLOUR, "500", Unit.G)
    assert run([used(FLOUR, "200", Unit.G)], [flour_bag, flour]).updated == {flour.id: D(300)}


def test_to_taste_takes_nothing():
    salt = lot(SALT, "500", Unit.G)
    assert run([used(SALT, quantity=None)], [salt]) == PantryChanges({}, set())


def test_missing_ingredient_changes_nothing_and_is_reported():
    flour = lot(FLOUR, "500", Unit.G)
    assert run([used(EGG, "2")], [flour]) == PantryChanges({}, set(), [NotTaken(EGG, D(2), Unit.PCS)])


def test_missing_amount_is_scaled_to_servings():
    assert run([used(EGG, "2")], [], servings=6).not_taken == [NotTaken(EGG, D(3), Unit.PCS)]


def test_only_expired_counts_as_missing():
    expired = lot(quantity="6", expires=date(2026, 12, 1))
    assert run([used(quantity="2")], [expired]) == PantryChanges({}, set(), [NotTaken(EGG, D(2), Unit.PCS)])


def test_units_that_cant_be_compared_count_as_not_taken():
    flour_bag = lot(FLOUR, "1", Unit.PCS)
    assert run([used(FLOUR, "200", Unit.G)], [flour_bag]) == PantryChanges(
        {}, set(), [NotTaken(FLOUR, D(200), Unit.G)]
    )


def test_enough_reports_nothing_missing():
    assert run([used(quantity="2")], [lot(quantity="6")]).not_taken == []


def test_same_ingredient_twice_adds_up():
    eggs = lot(quantity="6")
    # e.g. 2 eggs for the dough and 1 for brushing
    assert run([used(quantity="2"), used(quantity="1")], [eggs]).updated == {eggs.id: D(3)}


def test_rounds_to_the_database_precision():
    flour = lot(FLOUR, "1", Unit.KG)
    # 100 g for 3 servings of a 7-serving recipe: 42.857... g
    assert run([used(FLOUR, "100", Unit.G)], [flour], servings=3, recipe_servings=7).updated == {
        flour.id: D("0.957")
    }


def test_fefo_order():
    no_date = lot(expires=None)
    late = lot(expires=date(2026, 12, 30))
    soon = lot(expires=date(2026, 12, 13))
    assert fefo_order([no_date, late, soon]) == [soon, late, no_date]


def test_never_goes_negative():
    # 1 tbsp (15 ml) used as 3 tsp: converting there and back must not leave a negative rest.
    oil = lot(uuid.uuid4(), "1", Unit.TBSP)
    changes = run([used(oil.ingredient_id, "3", Unit.TSP)], [oil])
    assert changes.removed == {oil.id}
    assert all(q > 0 for q in changes.updated.values())


def test_tiny_rest_is_removed():
    flour = lot(FLOUR, "0.0004", Unit.KG)
    assert run([used(FLOUR, "0.3", Unit.G)], [flour]).removed == {flour.id}


def test_servings_must_be_positive():
    with pytest.raises(ValueError):
        run([used()], [lot()], servings=0)


# ---------- Across kinds of unit, with the ingredient's weights ----------


def test_teaspoons_are_taken_from_an_item_kept_in_grams():
    cumin = Used(EGG, D("2"), Unit.TSP, Weights(tsp_grams=D("2.1")))  # 2 tsp = 4.2 g
    jar = lot(quantity="50", unit=Unit.G)
    changes = run([cumin], [jar])
    assert changes.updated == {jar.id: D("45.800")}
    assert changes.not_taken == []


def test_pieces_are_taken_from_an_item_kept_in_kilos():
    onions = Used(EGG, D("2"), Unit.PCS, Weights(piece_grams=D("150")))  # 2 onions = 300 g
    bag = lot(quantity="1", unit=Unit.KG)
    assert run([onions], [bag]).updated == {bag.id: D("0.700")}


def test_without_the_weight_nothing_is_taken():
    bag = lot(quantity="1", unit=Unit.KG)
    changes = run([used(quantity="2", unit=Unit.PCS)], [bag])
    assert changes.updated == {}
    assert [n.quantity for n in changes.not_taken] == [D("2")]
