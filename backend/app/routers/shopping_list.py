"""The user's shopping list: their own items, a recipe's missing ingredients, and ticking off what was bought.

The logic (what's missing, merging duplicates) is in app/recipes/shopping_list.py.
"""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import CurrentUser
from app.models import Ingredient, PantryItem, Recipe, ShoppingListItem
from app.recipes.language import get_language, pick
from app.recipes.pantry_match import PantryStock
from app.recipes.recipe_lines import NeededLine, needed_lines, parse_choices
from app.recipes.shopping_list import ListLine, RecipeLine, ToBuy, find_merge, missing_ingredients
from app.recipes.units import NO_WEIGHTS, Unit, Weights
from app.recommendations.weights import get_dietary_restrictions
from app.routers.pantry_item import _estimate, _find_matching_item, _merge_into, _new_item
from app.schemas.pantry_item import PantryItemCreate
from app.schemas.recipe import IngredientRead
from app.schemas.shopping_list_item import (
    AddFromRecipe,
    MissingIngredient,
    PurchaseRequest,
    PurchaseResult,
    ShoppingListItemCreate,
    ShoppingListItemRead,
    ShoppingListItemUpdate,
)

router = APIRouter(tags=["shopping list"])
DB = Annotated[Session, Depends(get_db)]
Lang = Annotated[str, Depends(get_language)]


@router.get("/me/shopping-list-items", response_model=list[ShoppingListItemRead])
def list_items(user: CurrentUser, db: DB):
    """Items still to buy first, then bought ones; each group in the order they were added,
    and by name for items added together (from one recipe)."""
    return db.scalars(
        select(ShoppingListItem)
        .where(ShoppingListItem.user_id == user.id)
        .order_by(ShoppingListItem.purchased, ShoppingListItem.created_at, ShoppingListItem.name)
    ).all()


@router.post(
    "/me/shopping-list-items", response_model=ShoppingListItemRead, status_code=status.HTTP_201_CREATED
)
def add_item(body: ShoppingListItemCreate, user: CurrentUser, db: DB):
    """Add an item. If the same item is already on the list (not bought), it's merged into it."""
    _check_ingredient_exists(db, body.ingredient_id)
    item = _add(db, user.id, body.name, body.quantity, body.unit, body.ingredient_id)
    db.commit()
    db.refresh(item)
    return item


@router.get("/me/recipes/{recipe_id}/missing", response_model=list[MissingIngredient])
def preview_missing(
    recipe_id: uuid.UUID,
    user: CurrentUser,
    db: DB,
    lang: Lang,
    servings: Annotated[int | None, Query(ge=1, le=50, description="Default: the recipe's own")] = None,
    choose: Annotated[
        list[str] | None,
        Query(description="The user's swaps, as original:substitute slugs, e.g. egg:tofu. egg:egg keeps the egg"),
    ] = None,
):
    """What the user's pantry lacks for a recipe, without adding anything (the preview window)."""
    lines, to_buy = _missing_for_recipe(db, user.id, recipe_id, servings, parse_choices(choose))
    ingredients = {n.ingredient.id: n.ingredient for n in lines}
    return [
        MissingIngredient(
            ingredient=IngredientRead(
                id=ingredients[b.ingredient_id].id,
                slug=ingredients[b.ingredient_id].slug,
                name=pick(ingredients[b.ingredient_id].name, lang) or ingredients[b.ingredient_id].slug,
                default_unit=ingredients[b.ingredient_id].default_unit,
            ),
            quantity=b.quantity,
            unit=b.unit,
        )
        for b in to_buy
    ]


@router.post("/me/shopping-list-items/from-recipe/{recipe_id}", response_model=list[ShoppingListItemRead])
def add_from_recipe(recipe_id: uuid.UUID, body: AddFromRecipe, user: CurrentUser, db: DB, lang: Lang):
    """Add what the user's pantry is missing for a recipe. Returns the items added or increased.

    Uses the same check as the recipe page: optional ingredients, staples and ingredients the
    user's diet leaves out aren't added, and substitutes are added instead of what breaks it
    (app/recipes/recipe_lines.py). With `ingredient_ids`, only those are added.
    """
    lines, to_buy = _missing_for_recipe(db, user.id, recipe_id, body.servings, body.swaps)
    if body.ingredient_ids is not None:
        keep = set(body.ingredient_ids)
        to_buy = [b for b in to_buy if b.ingredient_id in keep]

    ingredients = {n.ingredient.id: n.ingredient for n in lines}
    items: dict[uuid.UUID, ShoppingListItem] = {}  # by id, as two may merge into one line
    for buy in to_buy:
        name = pick(ingredients[buy.ingredient_id].name, lang) or ingredients[buy.ingredient_id].slug
        item = _add(db, user.id, name, buy.quantity, buy.unit, buy.ingredient_id)
        items[item.id] = item
    db.commit()
    for item in items.values():
        db.refresh(item)
    return list(items.values())


def _missing_for_recipe(
    db: Session, user_id: uuid.UUID, recipe_id: uuid.UUID, servings: int | None, choices: dict[str, str]
) -> tuple[list[NeededLine], list[ToBuy]]:
    recipe = db.scalar(select(Recipe).where(Recipe.id == recipe_id).options(selectinload(Recipe.ingredients)))
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found")

    needed = needed_lines(db, recipe, get_dietary_restrictions(db, user_id), choices)
    lines = [
        RecipeLine(
            n.ingredient.id, n.quantity, n.unit, n.optional, n.ingredient.is_staple, Weights.of(n.ingredient)
        )
        for n in needed
    ]
    stock = [
        PantryStock(p.ingredient_id, p.quantity, Unit(p.unit), p.use_by)
        for p in db.scalars(
            select(PantryItem).where(PantryItem.user_id == user_id, PantryItem.ingredient_id.is_not(None))
        )
    ]
    return needed, missing_ingredients(lines, stock, servings or recipe.servings, recipe.servings, date.today())


@router.post("/me/shopping-list-items/purchase", response_model=PurchaseResult)
def purchase(body: PurchaseRequest, user: CurrentUser, db: DB):
    """Mark the ticked-off items as bought, and add them to the pantry.

    Items already bought aren't added to the pantry again. Items with no amount ("bread") can't
    go into the pantry, which needs one: they're only marked bought.
    """
    items = db.scalars(
        select(ShoppingListItem)
        .where(ShoppingListItem.user_id == user.id, ShoppingListItem.id.in_(set(body.item_ids)))
        # Only this table: the ingredient comes with an outer join, which Postgres can't lock.
        .with_for_update(of=ShoppingListItem)
    ).all()
    if len(items) != len(set(body.item_ids)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    now = datetime.now(timezone.utc)
    pantry_items: dict[uuid.UUID, PantryItem] = {}
    for item in items:
        if item.purchased:
            continue
        item.purchased = True
        item.purchased_at = now
        if body.add_to_pantry and item.quantity is not None and item.unit is not None:
            pantry_item = _add_to_pantry(db, user.id, item)
            pantry_items[pantry_item.id] = pantry_item
    db.commit()
    for obj in [*items, *pantry_items.values()]:
        db.refresh(obj)
    return PurchaseResult(items=items, pantry_items=list(pantry_items.values()))


# Before /{item_id}, so "purchased" isn't read as an item id.
@router.delete("/me/shopping-list-items/purchased", status_code=status.HTTP_204_NO_CONTENT)
def clear_purchased(user: CurrentUser, db: DB):
    """Remove every item already bought."""
    db.execute(
        delete(ShoppingListItem).where(ShoppingListItem.user_id == user.id, ShoppingListItem.purchased.is_(True))
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/me/shopping-list-items/{item_id}", response_model=ShoppingListItemRead)
def edit_item(item_id: uuid.UUID, body: ShoppingListItemUpdate, user: CurrentUser, db: DB):
    """Change an item. `purchased` only ticks it on or off: use /purchase to also fill the pantry."""
    item = _get_item(db, user.id, item_id)
    changes = body.model_dump(exclude_unset=True)
    _check_ingredient_exists(db, changes.get("ingredient_id"))

    purchased = changes.pop("purchased", None)
    if purchased is not None and purchased != item.purchased:
        item.purchased = purchased
        item.purchased_at = datetime.now(timezone.utc) if purchased else None
    for field, value in changes.items():
        setattr(item, field, value)
    if (item.quantity is None) != (item.unit is None):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Give both quantity and unit, or neither"
        )

    db.commit()
    db.refresh(item)
    return item


@router.delete("/me/shopping-list-items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: uuid.UUID, user: CurrentUser, db: DB):
    db.delete(_get_item(db, user.id, item_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _get_item(db: Session, user_id: uuid.UUID, item_id: uuid.UUID) -> ShoppingListItem:
    item = db.scalar(
        select(ShoppingListItem).where(ShoppingListItem.id == item_id, ShoppingListItem.user_id == user_id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return item


def _check_ingredient_exists(db: Session, ingredient_id: uuid.UUID | None) -> None:
    if ingredient_id is not None and db.get(Ingredient, ingredient_id) is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unknown ingredient_id")


def _add(
    db: Session,
    user_id: uuid.UUID,
    name: str,
    quantity: Decimal | None,
    unit: Unit | None,
    ingredient_id: uuid.UUID | None,
) -> ShoppingListItem:
    """Merge into the same item if it's on the list and not bought yet, else add a new line. Not committed."""
    # Locked, so two requests at once can't both add a line for the same item.
    open_items = db.scalars(
        select(ShoppingListItem)
        .where(ShoppingListItem.user_id == user_id, ShoppingListItem.purchased.is_(False))
        .order_by(ShoppingListItem.created_at, ShoppingListItem.id)
        .with_for_update(of=ShoppingListItem)
    ).all()
    lines = [
        ListLine(i.id, i.ingredient_id, i.name, i.quantity, Unit(i.unit) if i.unit else None) for i in open_items
    ]
    # The ingredient's weights let "2 pcs" of onion merge into a line of "1 kg".
    ingredient = db.get(Ingredient, ingredient_id) if ingredient_id is not None else None
    weights = Weights.of(ingredient) if ingredient is not None else NO_WEIGHTS
    merge = find_merge(lines, ingredient_id, name, quantity, unit, weights)
    if merge is None:
        item = ShoppingListItem(
            user_id=user_id, name=name, quantity=quantity, unit=unit, ingredient_id=ingredient_id
        )
        db.add(item)
        db.flush()  # gives it an id, and lets the next _add in this request see it
        return item

    item = next(i for i in open_items if i.id == merge.line_id)
    item.quantity = merge.quantity
    item.unit = merge.unit
    db.flush()
    return item


def _add_to_pantry(db: Session, user_id: uuid.UUID, item: ShoppingListItem) -> PantryItem:
    """Same as adding it on the pantry page: merged into the same pantry item if there is one. Not committed."""
    body = PantryItemCreate(
        name=item.name, quantity=item.quantity, unit=Unit(item.unit), ingredient_id=item.ingredient_id
    )
    guess = _estimate(db, body)
    pantry_item = _find_matching_item(db, user_id, body, guess)
    if pantry_item is None:
        pantry_item = _new_item(user_id, body, guess)
        db.add(pantry_item)
    else:
        _merge_into(db, pantry_item, body)
    db.flush()
    return pantry_item
