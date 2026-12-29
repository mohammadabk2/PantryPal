import uuid
from datetime import date
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from app.recipes.pantry_match import PantryStock
from app.recipes.shopping_list import ListLine, Merge, RecipeLine, ToBuy, find_merge, missing_ingredients, scale
from app.recipes.units import Unit, Weights
from app.schemas.shopping_list_item import ShoppingListItemCreate, ShoppingListItemUpdate

EGG = uuid.uuid4()
FLOUR = uuid.uuid4()
MILK = uuid.uuid4()
SALT = uuid.uuid4()
CHEESE = uuid.uuid4()
TODAY = date(2026, 12, 12)


def line(ingredient=EGG, quantity="4", unit=Unit.PCS, optional=False, staple=False):
    return RecipeLine(ingredient, D(quantity) if quantity else None, unit if quantity else None, optional, staple)


def stock(ingredient=EGG, quantity="2", unit=Unit.PCS, expires=None):
    return PantryStock(ingredient, D(quantity), unit, expires)


def missing(lines, pantry, servings=4, recipe_servings=4):
    return missing_ingredients(lines, pantry, servings, recipe_servings, TODAY)


# ---------- What a recipe still needs ----------


def test_scale():
    assert scale(D(200), 6, 4) == D(300)


def test_missing_ingredient_is_bought_in_full():
    assert missing([line()], []) == [ToBuy(EGG, D(4), Unit.PCS)]


def test_not_enough_buys_only_the_rest():
    assert missing([line()], [stock(quantity="1")]) == [ToBuy(EGG, D(3), Unit.PCS)]


def test_enough_buys_nothing():
    assert missing([line()], [stock(quantity="6")]) == []


def test_scales_to_servings():
    # Recipe for 4 needs 4 eggs; 6 servings need 6, the pantry has 2.
    assert missing([line()], [stock()], servings=6) == [ToBuy(EGG, D(4), Unit.PCS)]


def test_converts_units():
    # Needs 500 g, has 0.2 kg: buy 300 g, in the recipe's unit.
    assert missing([line(FLOUR, "500", Unit.G)], [stock(FLOUR, "0.2", Unit.KG)]) == [ToBuy(FLOUR, D(300), Unit.G)]


def test_expired_pantry_items_dont_count():
    assert missing([line()], [stock(quantity="6", expires=date(2026, 12, 1))]) == [ToBuy(EGG, D(4), Unit.PCS)]


def test_optional_ingredients_are_skipped():
    assert missing([line(CHEESE, "80", Unit.G, optional=True)], []) == []


def test_staples_are_skipped():
    assert missing([line(SALT, "5", Unit.G, staple=True)], []) == []


def test_units_that_cant_be_compared_are_skipped():
    # The user has some flour ("1 pcs"); we can't tell if it's 500 g, so don't add it.
    assert missing([line(FLOUR, "500", Unit.G)], [stock(FLOUR, "1", Unit.PCS)]) == []


def test_to_taste_ingredient_missing_is_added_without_amount():
    assert missing([line(MILK, quantity=None)], []) == [ToBuy(MILK, None, None)]


def test_rounds_up_to_the_database_precision():
    # 100 g for 1 serving of a 3-serving recipe: 33.333... g, buy 33.334 g.
    assert missing([line(FLOUR, "100", Unit.G)], [], servings=1, recipe_servings=3) == [
        ToBuy(FLOUR, D("33.334"), Unit.G)
    ]


def test_pieces_round_up_to_whole_ones():
    # Half a pepper for 2 servings: buy one.
    assert missing([line(EGG, "1", Unit.PCS)], [], servings=2) == [ToBuy(EGG, D(1), Unit.PCS)]
    # Needs 3, has 1.5: buy 2.
    assert missing([line(EGG, "3", Unit.PCS)], [stock(quantity="1.5")]) == [ToBuy(EGG, D(2), Unit.PCS)]


def test_servings_must_be_positive():
    with pytest.raises(ValueError):
        missing([line()], [], servings=0)


# ---------- Duplicates on the list ----------


def list_line(ingredient=EGG, name="Eggs", quantity="2", unit=Unit.PCS):
    return ListLine(uuid.uuid4(), ingredient, name, D(quantity) if quantity else None, unit if quantity else None)


def test_new_item_has_no_line():
    assert find_merge([list_line(FLOUR)], EGG, "Eggs", D(2), Unit.PCS) is None


def test_same_ingredient_adds_up():
    eggs = list_line()
    assert find_merge([eggs], EGG, "ביצים", D(3), Unit.PCS) == Merge(eggs.id, D(5), Unit.PCS)


def test_adds_up_in_the_lines_unit():
    flour = list_line(FLOUR, "Flour", "1", Unit.KG)
    assert find_merge([flour], FLOUR, "Flour", D(250), Unit.G) == Merge(flour.id, D("1.25"), Unit.KG)


def test_units_that_cant_be_compared_stay_separate():
    flour = list_line(FLOUR, "Flour", "1", Unit.PCS)
    assert find_merge([flour], FLOUR, "Flour", D(250), Unit.G) is None


def test_picks_the_line_it_can_add_to():
    bag = list_line(FLOUR, "Flour", "1", Unit.PCS)
    grams = list_line(FLOUR, "Flour", "200", Unit.G)
    assert find_merge([bag, grams], FLOUR, "Flour", D(300), Unit.G) == Merge(grams.id, D(500), Unit.G)


def test_unlinked_items_merge_by_name_in_any_case():
    bread = list_line(None, "Bread", "1", Unit.PCS)
    assert find_merge([bread], None, "  bread ", D(1), Unit.PCS) == Merge(bread.id, D(2), Unit.PCS)


def test_unlinked_item_doesnt_merge_into_a_linked_one():
    eggs = list_line(EGG, "Eggs")
    assert find_merge([eggs], None, "Eggs", D(2), Unit.PCS) is None


def test_no_amount_adds_nothing():
    eggs = list_line()
    assert find_merge([eggs], EGG, "Eggs", None, None) == Merge(eggs.id, D(2), Unit.PCS)


def test_line_without_amount_gets_one():
    eggs = list_line(quantity=None)
    assert find_merge([eggs], EGG, "Eggs", D(6), Unit.PCS) == Merge(eggs.id, D(6), Unit.PCS)


# ---------- Request validation ----------


def test_create_needs_quantity_and_unit_together():
    with pytest.raises(ValidationError):
        ShoppingListItemCreate(name="Milk", quantity=D(1))
    with pytest.raises(ValidationError):
        ShoppingListItemCreate(name="Milk", unit=Unit.L)
    assert ShoppingListItemCreate(name="Bread").quantity is None
    assert ShoppingListItemCreate(name="Milk", quantity=D(1), unit=Unit.L).unit == Unit.L


def test_create_rejects_empty_name_and_zero_quantity():
    with pytest.raises(ValidationError):
        ShoppingListItemCreate(name="   ")
    with pytest.raises(ValidationError):
        ShoppingListItemCreate(name="Milk", quantity=D(0), unit=Unit.L)


def test_update_needs_a_field():
    with pytest.raises(ValidationError):
        ShoppingListItemUpdate()


def test_update_cant_null_name_or_purchased():
    with pytest.raises(ValidationError):
        ShoppingListItemUpdate(name=None)
    with pytest.raises(ValidationError):
        ShoppingListItemUpdate(purchased=None)


def test_update_can_clear_the_amount():
    update = ShoppingListItemUpdate(quantity=None, unit=None)
    assert update.model_dump(exclude_unset=True) == {"quantity": None, "unit": None}



# ---------- Across kinds of unit, with the ingredient's weights ----------

ONION = Weights(piece_grams=D("150"))


def test_missing_uses_the_ingredients_weight():
    onions = RecipeLine(EGG, D("4"), Unit.PCS, False, False, ONION)  # 4 onions = 600 g
    assert missing([onions], [stock(quantity="0.3", unit=Unit.KG)]) == [ToBuy(EGG, D("2"), Unit.PCS)]


def test_pieces_merge_into_a_line_in_kilos_with_the_weight():
    lines = [ListLine(uuid.uuid4(), EGG, "onion", D("1"), Unit.KG)]
    merge = find_merge(lines, EGG, "onion", D("2"), Unit.PCS, ONION)
    assert merge == Merge(lines[0].id, D("1.300"), Unit.KG)
    assert find_merge(lines, EGG, "onion", D("2"), Unit.PCS) is None  # no weight: a separate line


def test_items_matched_by_name_ignore_weights():
    lines = [ListLine(uuid.uuid4(), None, "onion", D("1"), Unit.KG)]
    assert find_merge(lines, None, "onion", D("2"), Unit.PCS, ONION) is None
