import uuid
from datetime import date
from decimal import Decimal as D

from app.recipes.pantry_match import Match, Needed, PantryStock, Status
from app.recipes.pantry_match import match as match_on
from app.recipes.units import Unit

EGG = uuid.uuid4()
FLOUR = uuid.uuid4()
SALT = uuid.uuid4()
TODAY = date(2026, 11, 30)


def match(needed, items):
    return match_on(needed, items, TODAY)


def need(ingredient=EGG, quantity="4", unit=Unit.PCS, staple=False):
    return Needed(ingredient, D(quantity) if quantity else None, unit if quantity else None, staple)


def stock(ingredient=EGG, quantity="2", unit=Unit.PCS, expires=None):
    return PantryStock(ingredient, D(quantity), unit, expires)


def test_missing():
    assert match(need(), [stock(ingredient=FLOUR)]) == Match(Status.MISSING)


def test_staple_not_in_pantry():
    assert match(need(SALT, quantity=None, staple=True), []) == Match(Status.STAPLE)


def test_enough():
    assert match(need(), [stock(quantity="6")]).status == Status.HAVE


def test_not_enough_says_how_much_is_missing():
    assert match(need(), [stock(quantity="2")]) == Match(Status.NOT_ENOUGH, missing_quantity=D(2))


def test_adds_up_several_items_and_converts_units():
    result = match(need(FLOUR, "1", Unit.KG), [stock(FLOUR, "300", Unit.G), stock(FLOUR, "0.5", Unit.KG)])
    assert result == Match(Status.NOT_ENOUGH, missing_quantity=D("0.2"))


def test_amounts_that_cant_be_compared_are_unknown():
    assert match(need(FLOUR, "2", Unit.TBSP), [stock(FLOUR, "500", Unit.G)]) == Match(Status.UNKNOWN)


def test_to_taste_counts_as_have():
    assert match(need(SALT, quantity=None), [stock(SALT, "1", Unit.KG)]).status == Status.HAVE


def test_soonest_expiry():
    result = match(need(), [stock(expires=date(2026, 12, 5)), stock(expires=date(2026, 12, 1)), stock()])
    assert result.expires_on == date(2026, 12, 1)


def test_partly_comparable():
    items = [stock(FLOUR, "100", Unit.G), stock(FLOUR, "1", Unit.CUP)]
    assert match(need(FLOUR, "100", Unit.G), items).status == Status.HAVE
    assert match(need(FLOUR, "200", Unit.G), items) == Match(Status.UNKNOWN)


def test_expired_items_dont_count():
    yesterday = date(2026, 11, 29)
    assert match(need(), [stock(quantity="6", expires=yesterday)]) == Match(Status.MISSING)
    result = match(need(), [stock(quantity="6", expires=yesterday), stock(quantity="2")])
    assert result == Match(Status.NOT_ENOUGH, missing_quantity=D(2))


def test_usable_on_the_expiration_date():
    assert match(need(), [stock(quantity="6", expires=TODAY)]) == Match(Status.HAVE, expires_on=TODAY)


def test_expired_staple_is_still_a_staple():
    items = [stock(SALT, "1", Unit.KG, date(2026, 11, 29))]
    assert match(need(SALT, "5", Unit.G, staple=True), items) == Match(Status.STAPLE)


def test_too_little_or_incomparable_staple_is_a_staple():
    needed = need(SALT, "50", Unit.G, staple=True)
    assert match(needed, [stock(SALT, "5", Unit.G)]) == Match(Status.STAPLE)
    assert match(needed, [stock(SALT, "1", Unit.TBSP)]) == Match(Status.STAPLE)
