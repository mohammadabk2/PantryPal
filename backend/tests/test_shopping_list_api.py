"""Shopping list endpoints against the real database.

Each test runs in a transaction that is rolled back at the end, so nothing is saved, and makes
its own users, ingredients and recipe (it doesn't depend on the seed data). Skipped when the
database isn't running (start it with `docker compose up -d`, then `alembic upgrade head`).
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.dependencies import get_current_user
from app.main import app
from app.models import Ingredient, PantryItem, Recipe, RecipeIngredient, User

ITEMS = "/api/me/shopping-list-items"


@pytest.fixture
def db():
    try:
        conn = engine.connect()
    except OperationalError:
        pytest.skip("database not running")
    tx = conn.begin()
    # Commits inside the endpoints only release a savepoint; the rollback below undoes everything.
    session = Session(bind=conn, autoflush=False, expire_on_commit=False, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        tx.rollback()
        conn.close()


def make_user(db: Session) -> User:
    user = User(email=f"{uuid.uuid4()}@example.invalid", password_hash="x", display_name="test")
    db.add(user)
    db.flush()
    return user


class Client:
    """A test client that is logged in as `as_user`, which tests can switch."""

    def __init__(self, db: Session, user: User):
        self.as_user = user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_user] = lambda: self.as_user
        self.http = TestClient(app)

    def __getattr__(self, name):
        return getattr(self.http, name)


@pytest.fixture
def alice(db):
    return make_user(db)


@pytest.fixture
def bob(db):
    return make_user(db)


@pytest.fixture
def client(db, alice):
    c = Client(db, alice)
    yield c
    app.dependency_overrides.clear()


def make_ingredient(db: Session, name: str, unit: str = "g", staple: bool = False) -> Ingredient:
    ingredient = Ingredient(
        slug=f"test_{name}_{uuid.uuid4().hex[:8]}",
        name={"en": name.capitalize(), "he": f"{name}-he"},
        default_unit=unit,
        is_staple=staple,
    )
    db.add(ingredient)
    db.flush()
    return ingredient


@pytest.fixture
def kitchen(db):
    """A recipe for 4: 500 g flour, 4 eggs, 2 tbsp oil (staple), 80 g cheese (optional)."""
    flour = make_ingredient(db, "flour")
    egg = make_ingredient(db, "egg", "pcs")
    oil = make_ingredient(db, "oil", "ml", staple=True)
    cheese = make_ingredient(db, "cheese")
    recipe = Recipe(
        slug=f"test_recipe_{uuid.uuid4().hex[:8]}",
        title={"en": "Test pie"},
        steps={"en": ["Bake."]},
        servings=4,
        total_minutes=30,
    )
    recipe.ingredients = [
        RecipeIngredient(ingredient_id=flour.id, position=0, quantity=D(500), unit="g"),
        RecipeIngredient(ingredient_id=egg.id, position=1, quantity=D(4), unit="pcs"),
        RecipeIngredient(ingredient_id=oil.id, position=2, quantity=D(2), unit="tbsp"),
        RecipeIngredient(ingredient_id=cheese.id, position=3, quantity=D(80), unit="g", optional=True),
    ]
    db.add(recipe)
    db.flush()
    return {"recipe": recipe, "flour": flour, "egg": egg, "oil": oil, "cheese": cheese}


def add_pantry(db, user, ingredient, quantity, unit, expires=None, name=None):
    db.add(
        PantryItem(
            user_id=user.id,
            name=name or ingredient.name["en"],
            quantity=D(quantity),
            unit=unit,
            expiration_date=expires,
            ingredient_id=ingredient.id,
        )
    )
    db.flush()


def missing(client, recipe, servings=None):
    query = f"?servings={servings}" if servings else ""
    r = client.get(f"/api/me/recipes/{recipe.id}/missing{query}")
    assert r.status_code == 200, r.text
    return {m["ingredient"]["name"]: (D(m["quantity"]), m["unit"]) for m in r.json()}


# ---------- CRUD ----------


def test_crud(client):
    r = client.post(ITEMS, json={"name": "Milk", "quantity": "1", "unit": "l"})
    assert r.status_code == 201
    item = r.json()
    assert (item["name"], item["quantity"], item["unit"], item["purchased"]) == ("Milk", "1.000", "l", False)

    assert [i["id"] for i in client.get(ITEMS).json()] == [item["id"]]

    r = client.patch(f"{ITEMS}/{item['id']}", json={"name": "Oat milk", "quantity": "2"})
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["quantity"], r.json()["unit"]) == ("Oat milk", "2.000", "l")

    assert client.delete(f"{ITEMS}/{item['id']}").status_code == 204
    assert client.get(ITEMS).json() == []
    assert client.delete(f"{ITEMS}/{item['id']}").status_code == 404
    assert client.patch(f"{ITEMS}/{item['id']}", json={"name": "x"}).status_code == 404


def test_item_without_amount(client):
    r = client.post(ITEMS, json={"name": "Bread"})
    assert r.status_code == 201
    assert (r.json()["quantity"], r.json()["unit"]) == (None, None)


def test_invalid_requests(client):
    assert client.post(ITEMS, json={"name": "Milk", "quantity": "1"}).status_code == 422  # no unit
    assert client.post(ITEMS, json={"name": "   "}).status_code == 422
    assert client.post(ITEMS, json={"name": "Milk", "quantity": "0", "unit": "l"}).status_code == 422
    assert client.post(ITEMS, json={"name": "Milk", "unit": "box"}).status_code == 422
    assert client.post(ITEMS, json={"name": "Milk", "ingredient_id": str(uuid.uuid4())}).status_code == 422

    item = client.post(ITEMS, json={"name": "Milk", "quantity": "1", "unit": "l"}).json()
    # Clearing only the quantity would leave a unit with no amount.
    assert client.patch(f"{ITEMS}/{item['id']}", json={"quantity": None}).status_code == 422
    assert client.patch(f"{ITEMS}/{item['id']}", json={}).status_code == 422


def test_bought_items_listed_last(client):
    first = client.post(ITEMS, json={"name": "Apples"}).json()
    client.post(ITEMS, json={"name": "Bananas"})
    client.patch(f"{ITEMS}/{first['id']}", json={"purchased": True})
    assert [i["name"] for i in client.get(ITEMS).json()] == ["Bananas", "Apples"]


# ---------- Missing quantities ----------


def test_missing_everything(client, kitchen):
    # Staple oil and optional cheese are never added.
    assert missing(client, kitchen["recipe"]) == {"Flour": (D(500), "g"), "Egg": (D(4), "pcs")}


def test_not_enough_adds_only_the_rest(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["egg"], "1", "pcs")
    assert missing(client, kitchen["recipe"])["Egg"] == (D(3), "pcs")


def test_enough_adds_nothing(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["egg"], "12", "pcs")
    add_pantry(db, alice, kitchen["flour"], "1000", "g")
    assert missing(client, kitchen["recipe"]) == {}


def test_missing_scales_to_servings(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["egg"], "2", "pcs")
    # 8 servings need 8 eggs; 2 in the pantry.
    assert missing(client, kitchen["recipe"], servings=8)["Egg"] == (D(6), "pcs")


def test_preview_saves_nothing(client, kitchen):
    missing(client, kitchen["recipe"])
    assert client.get(ITEMS).json() == []


def test_add_only_the_chosen(client, kitchen):
    r = client.post(
        f"{ITEMS}/from-recipe/{kitchen['recipe'].id}",
        json={"ingredient_ids": [str(kitchen["egg"].id)]},
    )
    assert r.status_code == 200
    assert [(i["name"], i["quantity"]) for i in r.json()] == [("Egg", "4.000")]


def test_unknown_recipe(client):
    assert client.get(f"/api/me/recipes/{uuid.uuid4()}/missing").status_code == 404
    assert client.post(f"{ITEMS}/from-recipe/{uuid.uuid4()}", json={}).status_code == 404


# ---------- Expired ingredients ----------


def test_expired_pantry_items_dont_count(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["egg"], "12", "pcs", expires=date.today() - timedelta(days=1))
    assert missing(client, kitchen["recipe"])["Egg"] == (D(4), "pcs")


def test_item_expiring_today_still_counts(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["egg"], "12", "pcs", expires=date.today())
    assert "Egg" not in missing(client, kitchen["recipe"])


def test_only_fresh_items_are_added_up(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["egg"], "3", "pcs", expires=date.today() - timedelta(days=2), name="Old eggs")
    add_pantry(db, alice, kitchen["egg"], "1", "pcs", expires=date.today() + timedelta(days=5), name="New eggs")
    assert missing(client, kitchen["recipe"])["Egg"] == (D(3), "pcs")


# ---------- Unit conversions ----------


def test_pantry_in_another_unit_is_converted(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["flour"], "0.2", "kg")
    assert missing(client, kitchen["recipe"])["Flour"] == (D(300), "g")


def test_units_that_cant_be_compared_arent_added(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["flour"], "1", "pcs")  # "1 bag": can't tell if it's 500 g
    assert "Flour" not in missing(client, kitchen["recipe"])


def test_duplicate_merges_in_the_lines_unit(client, kitchen):
    flour = str(kitchen["flour"].id)
    client.post(ITEMS, json={"name": "Flour", "quantity": "1", "unit": "kg", "ingredient_id": flour})
    r = client.post(ITEMS, json={"name": "Flour", "quantity": "250", "unit": "g", "ingredient_id": flour})
    assert (r.json()["quantity"], r.json()["unit"]) == ("1.250", "kg")
    assert len(client.get(ITEMS).json()) == 1


# ---------- Duplicate ingredients ----------


def test_same_ingredient_merges_into_one_line(client, kitchen):
    egg = str(kitchen["egg"].id)
    client.post(ITEMS, json={"name": "Eggs", "quantity": "2", "unit": "pcs", "ingredient_id": egg})
    client.post(ITEMS, json={"name": "ביצים", "quantity": "6", "unit": "pcs", "ingredient_id": egg})
    items = client.get(ITEMS).json()
    assert [(i["quantity"], i["unit"]) for i in items] == [("8.000", "pcs")]


def test_unlinked_items_merge_by_name(client):
    client.post(ITEMS, json={"name": "Bread", "quantity": "1", "unit": "pcs"})
    client.post(ITEMS, json={"name": " bread ", "quantity": "1", "unit": "pcs"})
    assert [i["quantity"] for i in client.get(ITEMS).json()] == ["2.000"]


def test_recipe_merges_with_items_already_on_the_list(client, kitchen):
    client.post(ITEMS, json={"name": "Eggs", "quantity": "2", "unit": "pcs", "ingredient_id": str(kitchen["egg"].id)})
    client.post(f"{ITEMS}/from-recipe/{kitchen['recipe'].id}", json={})
    eggs = [i for i in client.get(ITEMS).json() if i["ingredient_id"] == str(kitchen["egg"].id)]
    assert [i["quantity"] for i in eggs] == ["6.000"]


def test_bought_line_isnt_merged_into(client, kitchen):
    egg = str(kitchen["egg"].id)
    first = client.post(ITEMS, json={"name": "Eggs", "quantity": "2", "unit": "pcs", "ingredient_id": egg}).json()
    client.post(f"{ITEMS}/purchase", json={"item_ids": [first["id"]], "add_to_pantry": False})
    second = client.post(ITEMS, json={"name": "Eggs", "quantity": "3", "unit": "pcs", "ingredient_id": egg}).json()
    assert second["id"] != first["id"]


# ---------- Purchased items ----------


def test_purchase_moves_items_to_the_pantry(db, client, alice, kitchen):
    flour = client.post(ITEMS, json={"name": "Flour", "quantity": "1", "unit": "kg", "ingredient_id": str(kitchen["flour"].id)}).json()
    bread = client.post(ITEMS, json={"name": "Bread"}).json()

    r = client.post(f"{ITEMS}/purchase", json={"item_ids": [flour["id"], bread["id"]]})
    assert r.status_code == 200
    assert all(i["purchased"] and i["purchased_at"] for i in r.json()["items"])
    # Bread has no amount, so only the flour goes into the pantry, linked.
    assert [(p["name"], p["quantity"], p["unit"], p["ingredient_id"]) for p in r.json()["pantry_items"]] == [
        ("Flour", "1.000", "kg", str(kitchen["flour"].id))
    ]

    # Buying it again doesn't add it to the pantry twice.
    again = client.post(f"{ITEMS}/purchase", json={"item_ids": [flour["id"]]}).json()
    assert again["pantry_items"] == []
    pantry = db.scalars(select(PantryItem).where(PantryItem.user_id == alice.id)).all()
    assert [(p.name, p.quantity) for p in pantry] == [("Flour", D(1))]


def test_purchase_merges_into_the_same_pantry_item(db, client, alice, kitchen):
    add_pantry(db, alice, kitchen["flour"], "0.5", "kg", name="Flour")
    item = client.post(ITEMS, json={"name": "Flour", "quantity": "1", "unit": "kg", "ingredient_id": str(kitchen["flour"].id)}).json()
    client.post(f"{ITEMS}/purchase", json={"item_ids": [item["id"]]})
    pantry = db.scalars(select(PantryItem).where(PantryItem.user_id == alice.id)).all()
    assert [p.quantity for p in pantry] == [D("1.5")]


def test_untick_keeps_the_pantry(db, client, alice):
    item = client.post(ITEMS, json={"name": "Rice", "quantity": "1", "unit": "kg"}).json()
    client.post(f"{ITEMS}/purchase", json={"item_ids": [item["id"]]})
    r = client.patch(f"{ITEMS}/{item['id']}", json={"purchased": False})
    assert (r.json()["purchased"], r.json()["purchased_at"]) == (False, None)
    assert len(db.scalars(select(PantryItem).where(PantryItem.user_id == alice.id)).all()) == 1


def test_clear_purchased(client):
    bought = client.post(ITEMS, json={"name": "Apples"}).json()
    client.post(ITEMS, json={"name": "Bananas"})
    client.post(f"{ITEMS}/purchase", json={"item_ids": [bought["id"]]})
    assert client.delete(f"{ITEMS}/purchased").status_code == 204
    assert [i["name"] for i in client.get(ITEMS).json()] == ["Bananas"]


# ---------- User data isolation ----------


def test_users_only_see_their_own_list(client, alice, bob):
    item = client.post(ITEMS, json={"name": "Alice's milk"}).json()

    client.as_user = bob
    assert client.get(ITEMS).json() == []
    assert client.patch(f"{ITEMS}/{item['id']}", json={"name": "Mine now"}).status_code == 404
    assert client.delete(f"{ITEMS}/{item['id']}").status_code == 404
    assert client.post(f"{ITEMS}/purchase", json={"item_ids": [item["id"]]}).status_code == 404

    client.as_user = alice
    assert [(i["name"], i["purchased"]) for i in client.get(ITEMS).json()] == [("Alice's milk", False)]


def test_same_item_isnt_merged_across_users(client, alice, bob):
    alices = client.post(ITEMS, json={"name": "Bread"}).json()
    client.as_user = bob
    bobs = client.post(ITEMS, json={"name": "Bread"}).json()
    assert bobs["id"] != alices["id"]


def test_clear_purchased_leaves_other_users_alone(client, alice, bob):
    item = client.post(ITEMS, json={"name": "Apples"}).json()
    client.post(f"{ITEMS}/purchase", json={"item_ids": [item["id"]], "add_to_pantry": False})
    client.as_user = bob
    client.delete(f"{ITEMS}/purchased")
    client.as_user = alice
    assert len(client.get(ITEMS).json()) == 1


def test_missing_uses_only_the_users_pantry(db, client, alice, bob, kitchen):
    add_pantry(db, bob, kitchen["egg"], "12", "pcs")  # Bob's eggs don't help Alice
    assert missing(client, kitchen["recipe"])["Egg"] == (D(4), "pcs")


def test_purchase_fills_only_the_buyers_pantry(db, client, alice, bob):
    item = client.post(ITEMS, json={"name": "Rice", "quantity": "1", "unit": "kg"}).json()
    client.post(f"{ITEMS}/purchase", json={"item_ids": [item["id"]]})
    assert db.scalars(select(PantryItem).where(PantryItem.user_id == bob.id)).all() == []
    assert len(db.scalars(select(PantryItem).where(PantryItem.user_id == alice.id)).all()) == 1
