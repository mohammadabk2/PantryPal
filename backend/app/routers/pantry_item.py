import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser
from app.models import Ingredient, PantryItem
from app.recipes.shelf_life import Estimate, clear_by, estimate
from app.recipes.units import Unit
from app.schemas.pantry_item import PantryItemCreate, PantryItemProlong, PantryItemRead, PantryItemUpdate

router = APIRouter(tags=["pantry"])
DB = Annotated[Session, Depends(get_db)]


@router.post(
    "/me/pantry-items",
    response_model=PantryItemRead,
    status_code=status.HTTP_201_CREATED,
)
def add_item(body: PantryItemCreate, user: CurrentUser, db: DB):
    _check_ingredient_exists(db, body.ingredient_id)
    guess = _estimate(db, body)
    item = _find_matching_item(db, user.id, body, guess)
    if item is None:
        item = _new_item(user.id, body, guess)
        db.add(item)
        try:
            db.commit()
        except IntegrityError:
            # Another request added the same item between our lookup and insert:
            # fall back to increasing that item's quantity.
            db.rollback()
            item = _find_matching_item(db, user.id, body, guess)
            if item is None:
                raise
            _merge_into(db, item, body)
            db.commit()
    else:
        _merge_into(db, item, body)
        db.commit()

    db.refresh(item)
    return item


def _estimate(db: Session, body: PantryItemCreate) -> Estimate | None:
    """When an item added today is probably gone. None if it has its own date or isn't fresh food."""
    if body.expiration_date is not None or body.ingredient_id is None:
        return None
    return estimate(db.get(Ingredient, body.ingredient_id), body.quantity, body.unit, date.today())


def _new_item(user_id: uuid.UUID, body: PantryItemCreate, guess: Estimate | None) -> PantryItem:
    return PantryItem(
        user_id=user_id,
        spoils_on=guess.spoils_on if guess else None,
        clear_by=guess.clear_by if guess else None,
        **body.model_dump(),
    )


def _find_matching_item(
    db: Session, user_id: uuid.UUID, body: PantryItemCreate, guess: Estimate | None
) -> PantryItem | None:
    """The item that `body` would duplicate: same user, name (any case), unit, expiration date and
    estimated spoil date (so today's milk isn't added to last week's)."""
    return db.scalar(
        select(PantryItem).where(
            PantryItem.user_id == user_id,
            func.lower(PantryItem.name) == body.name.lower(),
            PantryItem.unit == body.unit,
            PantryItem.expiration_date.is_(None)
            if body.expiration_date is None
            else PantryItem.expiration_date == body.expiration_date,
            PantryItem.spoils_on.is_(None) if guess is None else PantryItem.spoils_on == guess.spoils_on,
        )
    )


def _merge_into(db: Session, item: PantryItem, body: PantryItemCreate) -> None:
    item.quantity += body.quantity
    if item.barcode is None:
        item.barcode = body.barcode
    if item.ingredient_id is None:
        item.ingredient_id = body.ingredient_id
    if item.spoils_on is not None and item.clear_by is not None:
        # More of it takes longer to use up. Never earlier than a date the user already moved.
        ingredient = db.get(Ingredient, item.ingredient_id)
        if ingredient is not None:
            later = clear_by(ingredient, item.quantity, Unit(item.unit), date.today(), item.spoils_on)
            item.clear_by = max(item.clear_by, later)


def _check_ingredient_exists(db: Session, ingredient_id: uuid.UUID | None) -> None:
    if ingredient_id is not None and db.get(Ingredient, ingredient_id) is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unknown ingredient_id")


@router.get("/me/pantry-items", response_model=list[PantryItemRead])
def list_items(user: CurrentUser, db: DB):
    return db.scalars(
        select(PantryItem).where(PantryItem.user_id == user.id)
    ).all()


@router.patch("/me/pantry-items/{item_id}", response_model=PantryItemRead)
def edit_item(item_id: uuid.UUID, body: PantryItemUpdate, user: CurrentUser, db: DB):
    item = db.scalar(
        select(PantryItem).where(
            PantryItem.id == item_id,
            PantryItem.user_id == user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    changes = body.model_dump(exclude_unset=True)
    _check_ingredient_exists(db, changes.get("ingredient_id"))
    # The client sends every field, so look at what is really different.
    changed = {field for field, value in changes.items() if getattr(item, field) != value}
    for field, value in changes.items():
        setattr(item, field, value)
    _update_estimate(db, item, changed)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another pantry item already has this name, unit and expiration date",
        )
    db.refresh(item)
    return item


def _update_estimate(db: Session, item: PantryItem, changed: set[str]) -> None:
    """Keep the estimate in line with an edit of the `changed` fields."""
    ingredient = db.get(Ingredient, item.ingredient_id) if item.ingredient_id is not None else None
    today = date.today()
    guess = None
    if item.expiration_date is None:
        guess = estimate(ingredient, item.quantity, Unit(item.unit), today)
    if ingredient is None or guess is None:
        item.spoils_on = item.clear_by = None
    elif item.spoils_on is None or item.clear_by is None or "ingredient_id" in changed:
        # We don't know when it was bought, so count from now.
        item.spoils_on, item.clear_by = guess.spoils_on, guess.clear_by
    elif changed & {"quantity", "unit"} and item.clear_by <= item.spoils_on:
        # A new amount is used up on another day, but the food is as old as it was.
        item.clear_by = clear_by(ingredient, item.quantity, Unit(item.unit), today, item.spoils_on)


@router.post("/me/pantry-items/{item_id}/prolong", response_model=PantryItemRead)
def prolong_item(item_id: uuid.UUID, body: PantryItemProlong, user: CurrentUser, db: DB):
    """Keep an item with an estimated date `days` longer: from today, or from its date if that's later.

    The other answer, "yes, it's gone", is DELETE.
    """
    item = db.scalar(select(PantryItem).where(PantryItem.id == item_id, PantryItem.user_id == user.id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    if item.clear_by is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This item has no estimated date")
    item.clear_by = max(item.clear_by, date.today()) + timedelta(days=body.days)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/me/pantry-items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: uuid.UUID, user: CurrentUser, db: DB):
    item = db.scalar(
        select(PantryItem).where(
            PantryItem.id == item_id,
            PantryItem.user_id == user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)