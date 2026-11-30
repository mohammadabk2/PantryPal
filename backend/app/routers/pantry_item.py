import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser
from app.models import Ingredient, PantryItem
from app.schemas.pantry_item import PantryItemCreate, PantryItemRead, PantryItemUpdate

router = APIRouter(tags=["pantry"])
DB = Annotated[Session, Depends(get_db)]


@router.post(
    "/me/pantry-items",
    response_model=PantryItemRead,
    status_code=status.HTTP_201_CREATED,
)
def add_item(body: PantryItemCreate, user: CurrentUser, db: DB):
    _check_ingredient_exists(db, body.ingredient_id)
    item = _find_matching_item(db, user.id, body)
    if item is None:
        item = PantryItem(user_id=user.id, **body.model_dump())
        db.add(item)
        try:
            db.commit()
        except IntegrityError:
            # Another request added the same item between our lookup and insert:
            # fall back to increasing that item's quantity.
            db.rollback()
            item = _find_matching_item(db, user.id, body)
            if item is None:
                raise
            _merge_into(item, body)
            db.commit()
    else:
        _merge_into(item, body)
        db.commit()

    db.refresh(item)
    return item


def _find_matching_item(db: Session, user_id: uuid.UUID, body: PantryItemCreate) -> PantryItem | None:
    """The item that `body` would duplicate: same user, name (any case), unit and expiration date."""
    return db.scalar(
        select(PantryItem).where(
            PantryItem.user_id == user_id,
            func.lower(PantryItem.name) == body.name.lower(),
            PantryItem.unit == body.unit,
            PantryItem.expiration_date.is_(None)
            if body.expiration_date is None
            else PantryItem.expiration_date == body.expiration_date,
        )
    )


def _merge_into(item: PantryItem, body: PantryItemCreate) -> None:
    item.quantity += body.quantity
    if item.barcode is None:
        item.barcode = body.barcode
    if item.ingredient_id is None:
        item.ingredient_id = body.ingredient_id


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
    for field, value in changes.items():
        setattr(item, field, value)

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