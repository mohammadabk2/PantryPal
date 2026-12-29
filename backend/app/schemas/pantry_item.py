import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.recipes.shelf_life import Review
from app.recipes.units import Unit


ItemName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Barcode = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]
Quantity = Annotated[
    Decimal, Field(gt=0, max_digits=10, decimal_places=3)
]


class PantryItemCreate(BaseModel):
    name: ItemName
    quantity: Quantity
    unit: Unit
    expiration_date: date | None = None
    barcode: Barcode | None = None
    # The standard ingredient this item is (from GET /api/ingredients). Needed for recipe matching.
    ingredient_id: uuid.UUID | None = None


class PantryItemUpdate(BaseModel):
    name: ItemName | None = None
    quantity: Quantity | None = None
    unit: Unit | None = None
    expiration_date: date | None = None
    barcode: Barcode | None = None
    ingredient_id: uuid.UUID | None = None  # null unlinks the item

    @model_validator(mode="after")
    def validate_update_fields(self) -> "PantryItemUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        for field in ("name", "quantity", "unit"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class PantryItemProlong(BaseModel):
    days: Annotated[int, Field(ge=1, le=365)]


class LinkedIngredient(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    # Every language, {"en": ..., "he": ..., "ar": ...}: the client shows the one matching its UI.
    name: dict[str, str]


class PantryItemRead(PantryItemCreate):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    ingredient: LinkedIngredient | None
    # Estimates for fresh food with no expiration_date, else null (app/recipes/shelf_life.py).
    spoils_on: date | None
    clear_by: date | None
    # Set once clear_by has passed: probably "expired" or "finished", for the user to confirm.
    review: Review | None
