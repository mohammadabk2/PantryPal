from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser
from app.models.pantry_item import PantryItem

router = APIRouter(tags=["products"])

DB = Annotated[Session, Depends(get_db)]


@router.get("/products/{barcode}")
def get_product(barcode: str, user: CurrentUser, db: DB) -> dict[str, str]:
    name = db.scalar(
        select(PantryItem.name)
        .where(PantryItem.user_id == user.id, PantryItem.barcode == barcode)
        .limit(1)
    )
    if name is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    return {"barcode": barcode, "name": name}
