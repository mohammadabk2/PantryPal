import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import Ingredient, PantryItem

URL = "/api/me/pantry-items"


def add_item(client, headers, **fields):
    body = {"name": "Milk", "quantity": "1", "unit": "l", **fields}
    return client.post(URL, json=body, headers=headers)


def list_items(client, headers):
    response = client.get(URL, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def ingredient(db_session):
    egg = Ingredient(slug="test-egg", name={"en": "Egg", "he": "ביצה", "ar": "بيضة"}, default_unit="pcs")
    db_session.add(egg)
    db_session.commit()
    return egg


# --- Login required ---


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", URL),
        ("post", URL),
        ("patch", f"{URL}/{uuid.uuid4()}"),
        ("delete", f"{URL}/{uuid.uuid4()}"),
    ],
)
def test_requires_login(client, method, path):
    response = client.request(method, path, json={"name": "Milk", "quantity": "1", "unit": "l"})

    assert response.status_code == 401


def test_rejects_invalid_token(client):
    response = client.get(URL, headers={"Authorization": "Bearer not-a-real-token"})

    assert response.status_code == 401


# --- Add ---


def test_add_item(client, auth_headers, db_session):
    me = client.get("/api/auth/me", headers=auth_headers).json()

    response = add_item(
        client, auth_headers, name="Milk", quantity="1.5", unit="l", expiration_date="2030-01-31", barcode="7290000000001"
    )

    assert response.status_code == 201, response.text
    item = response.json()
    assert item["name"] == "Milk"
    assert Decimal(item["quantity"]) == Decimal("1.5")
    assert item["unit"] == "l"
    assert item["expiration_date"] == "2030-01-31"
    assert item["barcode"] == "7290000000001"
    assert item["user_id"] == me["id"]
    assert item["ingredient_id"] is None and item["ingredient"] is None
    # Really saved, not only returned.
    assert db_session.get(PantryItem, uuid.UUID(item["id"])) is not None


def test_add_matching_item_increases_quantity(client, auth_headers):
    first = add_item(client, auth_headers, name="Milk", quantity="1").json()

    response = add_item(client, auth_headers, name="  MILK ", quantity="2", barcode="123")

    assert response.status_code == 201
    merged = response.json()
    assert merged["id"] == first["id"]
    assert Decimal(merged["quantity"]) == Decimal(3)
    assert merged["name"] == "Milk"  # the first name is kept
    assert merged["barcode"] == "123"  # filled in because the first item had none
    assert len(list_items(client, auth_headers)) == 1


@pytest.mark.parametrize(
    "other",
    [
        {"unit": "ml"},
        {"expiration_date": "2030-02-01"},
        {"name": "Oat milk"},
    ],
)
def test_add_different_item_is_separate(client, auth_headers, other):
    add_item(client, auth_headers, expiration_date="2030-01-31")

    response = add_item(client, auth_headers, **{"expiration_date": "2030-01-31", **other})

    assert response.status_code == 201
    assert len(list_items(client, auth_headers)) == 2


def test_add_item_linked_to_ingredient(client, auth_headers, ingredient):
    response = add_item(client, auth_headers, name="Eggs", quantity="6", unit="pcs", ingredient_id=str(ingredient.id))

    assert response.status_code == 201, response.text
    linked = response.json()["ingredient"]
    assert linked["id"] == str(ingredient.id)
    assert linked["slug"] == "test-egg"
    assert linked["name"]["he"] == "ביצה"


def test_add_item_unknown_ingredient(client, auth_headers):
    response = add_item(client, auth_headers, ingredient_id=str(uuid.uuid4()))

    assert response.status_code == 422
    assert response.json()["detail"] == "Unknown ingredient_id"
    assert list_items(client, auth_headers) == []


@pytest.mark.parametrize(
    "bad",
    [
        {"quantity": "0"},
        {"quantity": "-1"},
        {"quantity": "1.2345"},  # more than 3 decimal places
        {"unit": "bottle"},
        {"name": "   "},
        {"name": "x" * 201},
        {"expiration_date": "not-a-date"},
        {"name": None},
    ],
)
def test_add_item_invalid(client, auth_headers, bad):
    response = add_item(client, auth_headers, **bad)

    assert response.status_code == 422
    assert list_items(client, auth_headers) == []


def test_add_item_missing_fields(client, auth_headers):
    response = client.post(URL, json={"name": "Milk"}, headers=auth_headers)

    assert response.status_code == 422


# --- List ---


def test_list_empty(client, auth_headers):
    assert list_items(client, auth_headers) == []


def test_list_shows_only_own_items(client, create_user):
    alice = create_user(email="alice@example.com")
    bob = create_user(email="bob@example.com")
    add_item(client, alice, name="Milk")
    add_item(client, alice, name="Bread", quantity="1", unit="pcs")
    add_item(client, bob, name="Rice", quantity="500", unit="g")

    assert sorted(i["name"] for i in list_items(client, alice)) == ["Bread", "Milk"]
    assert [i["name"] for i in list_items(client, bob)] == ["Rice"]


# --- Edit ---


def test_edit_only_changes_given_fields(client, auth_headers):
    item = add_item(client, auth_headers, quantity="1", expiration_date="2030-01-31", barcode="123").json()

    response = client.patch(f"{URL}/{item['id']}", json={"quantity": "2.5"}, headers=auth_headers)

    assert response.status_code == 200, response.text
    edited = response.json()
    assert Decimal(edited["quantity"]) == Decimal("2.5")
    assert edited["name"] == "Milk"
    assert edited["expiration_date"] == "2030-01-31"
    assert edited["barcode"] == "123"


def test_edit_null_clears_optional_fields(client, auth_headers, ingredient):
    item = add_item(
        client, auth_headers, expiration_date="2030-01-31", barcode="123", ingredient_id=str(ingredient.id)
    ).json()

    response = client.patch(
        f"{URL}/{item['id']}",
        json={"expiration_date": None, "barcode": None, "ingredient_id": None},
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text
    edited = response.json()
    assert edited["expiration_date"] is None
    assert edited["barcode"] is None
    assert edited["ingredient_id"] is None and edited["ingredient"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"name": None},
        {"quantity": None},
        {"unit": None},
        {"quantity": "0"},
        {"unit": "bottle"},
    ],
)
def test_edit_invalid(client, auth_headers, bad):
    item = add_item(client, auth_headers).json()

    response = client.patch(f"{URL}/{item['id']}", json=bad, headers=auth_headers)

    assert response.status_code == 422


def test_edit_unknown_ingredient(client, auth_headers):
    item = add_item(client, auth_headers).json()

    response = client.patch(f"{URL}/{item['id']}", json={"ingredient_id": str(uuid.uuid4())}, headers=auth_headers)

    assert response.status_code == 422
    assert response.json()["detail"] == "Unknown ingredient_id"


def test_edit_into_duplicate_conflicts(client, auth_headers):
    add_item(client, auth_headers, name="Milk")
    other = add_item(client, auth_headers, name="Oat milk").json()

    response = client.patch(f"{URL}/{other['id']}", json={"name": "milk"}, headers=auth_headers)

    assert response.status_code == 409
    # The failed edit was rolled back: both items are unchanged.
    assert sorted(i["name"] for i in list_items(client, auth_headers)) == ["Milk", "Oat milk"]


def test_edit_other_users_item_not_found(client, create_user):
    alice = create_user(email="alice@example.com")
    bob = create_user(email="bob@example.com")
    item = add_item(client, alice).json()

    response = client.patch(f"{URL}/{item['id']}", json={"quantity": "99"}, headers=bob)

    assert response.status_code == 404
    assert Decimal(list_items(client, alice)[0]["quantity"]) == Decimal(1)


def test_edit_missing_item_not_found(client, auth_headers):
    response = client.patch(f"{URL}/{uuid.uuid4()}", json={"quantity": "2"}, headers=auth_headers)

    assert response.status_code == 404


# --- Delete ---


def test_delete_item(client, auth_headers, db_session):
    item = add_item(client, auth_headers).json()

    response = client.delete(f"{URL}/{item['id']}", headers=auth_headers)

    assert response.status_code == 204
    assert response.content == b""
    assert list_items(client, auth_headers) == []
    assert db_session.scalar(select(PantryItem).where(PantryItem.id == uuid.UUID(item["id"]))) is None


def test_delete_twice_not_found(client, auth_headers):
    item = add_item(client, auth_headers).json()
    client.delete(f"{URL}/{item['id']}", headers=auth_headers)

    response = client.delete(f"{URL}/{item['id']}", headers=auth_headers)

    assert response.status_code == 404


def test_delete_other_users_item_not_found(client, create_user):
    alice = create_user(email="alice@example.com")
    bob = create_user(email="bob@example.com")
    item = add_item(client, alice).json()

    response = client.delete(f"{URL}/{item['id']}", headers=bob)

    assert response.status_code == 404
    assert len(list_items(client, alice)) == 1


def test_invalid_item_id(client, auth_headers):
    response = client.delete(f"{URL}/not-a-uuid", headers=auth_headers)

    assert response.status_code == 422
