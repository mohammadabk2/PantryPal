"""Estimated dates on pantry items: set when added, tagged when past, confirmed or prolonged."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Ingredient, PantryItem, Recipe, RecipeIngredient, ShoppingListItem
from tests.conftest import AuthClient

URL = "/api/me/pantry-items"


def day(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def client(db, alice):
    client = AuthClient(db, alice)
    yield client
    client.close()


@pytest.fixture
def milk(db):
    row = Ingredient(
        slug="t_milk", name={"en": "Milk"}, default_unit="ml", shelf_life_days=7, weekly_use=Decimal(2000)
    )
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def rice(db):
    row = Ingredient(slug="t_rice", name={"en": "Rice"}, default_unit="g")
    db.add(row)
    db.commit()
    return row


def add(client, ingredient, **fields):
    body = {"name": "Milk", "quantity": "1", "unit": "l", "ingredient_id": str(ingredient.id), **fields}
    response = client.post(URL, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def stored(db, user, ingredient, spoils: int, clear: int, quantity="1") -> PantryItem:
    """An item bought earlier, with its dates this many days from today."""
    item = PantryItem(
        user_id=user.id, name="Milk", quantity=Decimal(quantity), unit="l", ingredient_id=ingredient.id,
        spoils_on=date.fromisoformat(day(spoils)), clear_by=date.fromisoformat(day(clear)),
    )
    db.add(item)
    db.commit()
    return item


@pytest.fixture
def recipe(db, milk):
    row = Recipe(slug="t_pudding", title={"en": "Pudding"}, steps={"en": ["Mix."]}, servings=1, total_minutes=5)
    row.ingredients = [RecipeIngredient(ingredient_id=milk.id, position=0, quantity=Decimal(200), unit="ml")]
    db.add(row)
    db.commit()
    return row


def recipe_line(client, recipe):
    return client.get(f"/api/recipes/{recipe.id}").json()["ingredients"][0]


# --- Adding ---


def test_fresh_food_gets_an_estimate(client, milk):
    item = add(client, milk)
    assert (item["expiration_date"], item["spoils_on"], item["clear_by"], item["review"]) == (None, day(7), day(4), None)


def test_no_estimate_with_own_date_or_long_lasting_food(client, milk, rice):
    assert add(client, milk, expiration_date=day(2))["clear_by"] is None
    assert add(client, rice, name="Rice")["clear_by"] is None


def test_same_day_adds_merge_and_last_longer(client, milk):
    first = add(client, milk)
    second = add(client, milk, quantity="0.5")
    assert second["id"] == first["id"]
    assert Decimal(second["quantity"]) == Decimal("1.5")
    assert second["clear_by"] == day(6)  # 1.5 l at 2 l a week


def test_new_milk_is_not_added_to_old_milk(client, db, alice, milk):
    old = stored(db, alice, milk, spoils=2, clear=1)
    assert add(client, milk)["id"] != str(old.id)
    assert len(client.get(URL).json()) == 2


def test_buying_from_the_shopping_list_gets_an_estimate(client, db, alice, milk):
    line = ShoppingListItem(user_id=alice.id, name="Milk", quantity=Decimal(1), unit="l", ingredient_id=milk.id)
    db.add(line)
    db.commit()
    result = client.post("/api/me/shopping-list-items/purchase", json={"item_ids": [str(line.id)]}).json()
    assert result["pantry_items"][0]["clear_by"] == day(4)


# --- Tag, confirm, prolong ---


@pytest.mark.parametrize("spoils, clear, tag", [(3, -1, "finished"), (-1, -1, "expired"), (3, 0, None)])
def test_tag(client, db, alice, milk, spoils, clear, tag):
    stored(db, alice, milk, spoils, clear)
    assert client.get(URL).json()[0]["review"] == tag


def test_prolong_a_tagged_item_counts_from_today(client, db, alice, milk):
    item = stored(db, alice, milk, spoils=-5, clear=-5)
    kept = client.post(f"{URL}/{item.id}/prolong", json={"days": 3}).json()
    assert (kept["clear_by"], kept["review"]) == (day(3), None)


def test_prolong_before_the_date_counts_from_it(client, milk):
    item = add(client, milk)
    assert client.post(f"{URL}/{item['id']}/prolong", json={"days": 3}).json()["clear_by"] == day(7)


def test_confirming_deletes_it(client, db, alice, milk):
    item = stored(db, alice, milk, -1, -1)
    assert client.delete(f"{URL}/{item.id}").status_code == 204
    assert client.get(URL).json() == []


def test_prolong_errors(client, db, alice, bob, milk):
    item = add(client, milk)
    for days in (0, 366):
        assert client.post(f"{URL}/{item['id']}/prolong", json={"days": days}).status_code == 422
    assert client.post(f"{URL}/{uuid.uuid4()}/prolong", json={"days": 3}).status_code == 404
    dated = add(client, milk, expiration_date=day(2))
    assert client.post(f"{URL}/{dated['id']}/prolong", json={"days": 3}).status_code == 409
    client.as_user = bob
    assert client.post(f"{URL}/{item['id']}/prolong", json={"days": 3}).status_code == 404


# --- Editing ---


def edit(client, item, **fields):
    response = client.patch(f"{URL}/{item.id}", json=fields)
    assert response.status_code == 200, response.text
    return response.json()


def test_editing_the_amount_keeps_the_spoil_date(client, db, alice, milk):
    item = stored(db, alice, milk, spoils=5, clear=1)
    edited = edit(client, item, quantity="0.9")  # 0.9 l at 2 l a week: 4 days
    assert (edited["spoils_on"], edited["clear_by"]) == (day(5), day(4))


def test_editing_the_name_changes_no_dates(client, db, alice, milk):
    item = stored(db, alice, milk, spoils=5, clear=1)
    edited = edit(client, item, name="Oat", quantity="1", unit="l", expiration_date=None, ingredient_id=str(milk.id))
    assert (edited["spoils_on"], edited["clear_by"]) == (day(5), day(1))


def test_editing_the_amount_keeps_a_prolonged_date(client, db, alice, milk):
    item = stored(db, alice, milk, spoils=-2, clear=6)
    assert edit(client, item, quantity="0.1")["clear_by"] == day(6)


def test_own_date_or_unlinking_drops_the_estimate(client, db, alice, milk):
    item = stored(db, alice, milk, spoils=5, clear=1)
    assert edit(client, item, expiration_date=day(9))["clear_by"] is None
    assert edit(client, item, expiration_date=None)["clear_by"] == day(4)  # and back again
    assert edit(client, item, ingredient_id=None)["spoils_on"] is None


# --- Recipes ---


def test_recipe_uses_the_spoil_date_and_says_it_is_estimated(client, db, alice, milk, recipe):
    stored(db, alice, milk, spoils=5, clear=2)
    line = recipe_line(client, recipe)
    assert (line["status"], line["expires_on"], line["expires_on_estimated"]) == ("have", day(5), True)


def test_own_date_is_not_called_estimated(client, milk, recipe):
    add(client, milk, expiration_date=day(3))
    line = recipe_line(client, recipe)
    assert (line["expires_on"], line["expires_on_estimated"]) == (day(3), False)


@pytest.mark.parametrize("spoils", [-1, 3])
def test_tagged_items_do_not_count_until_kept(client, db, alice, milk, recipe, spoils):
    item = stored(db, alice, milk, spoils=spoils, clear=-1)
    assert recipe_line(client, recipe)["status"] == "missing"
    assert client.post(f"/api/me/recipes/{recipe.id}/cook", json={"servings": 1}).json()["pantry_items"] == []
    assert len(client.get(f"/api/me/recipes/{recipe.id}/missing").json()) == 1

    client.post(f"{URL}/{item.id}/prolong", json={"days": 3})
    assert recipe_line(client, recipe)["status"] == "have"
    assert client.post(f"/api/me/recipes/{recipe.id}/cook", json={"servings": 1}).json()["pantry_items"]
