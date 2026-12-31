import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.recipes.units import Unit
from app.schemas.recipe import IngredientRead, SwapChoices
from app.schemas.pantry_item import ItemName, LinkedIngredient, PantryItemRead, Quantity


class ShoppingListItemCreate(BaseModel):
    """POST /api/me/shopping-list-items. An item like one already on the list is merged into it."""

    name: ItemName
    # Both or neither: "500 g", or no amount at all ("bread").
    quantity: Quantity | None = None
    unit: Unit | None = None
    # The standard ingredient this is (from GET /api/ingredients), so it merges with recipe items
    # and goes into the pantry linked.
    ingredient_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def quantity_and_unit_together(self) -> "ShoppingListItemCreate":
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("Give both quantity and unit, or neither")
        return self


class ShoppingListItemUpdate(BaseModel):
    """PATCH /api/me/shopping-list-items/{id}. Only the fields sent change."""

    name: ItemName | None = None
    quantity: Quantity | None = None  # null with unit null: no amount
    unit: Unit | None = None
    ingredient_id: uuid.UUID | None = None  # null unlinks the item
    purchased: bool | None = None

    @model_validator(mode="after")
    def validate_update_fields(self) -> "ShoppingListItemUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        for field in ("name", "purchased"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        # Changing one without the other is checked against the stored item, in the router.
        if {"quantity", "unit"} <= self.model_fields_set and (self.quantity is None) != (self.unit is None):
            raise ValueError("Give both quantity and unit, or neither")
        return self


class ShoppingListItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    quantity: Decimal | None
    unit: Unit | None
    ingredient_id: uuid.UUID | None
    ingredient: LinkedIngredient | None  # every language: the client shows the one matching its UI
    purchased: bool
    purchased_at: datetime | None
    created_at: datetime


class MissingIngredient(BaseModel):
    """GET /api/me/recipes/{id}/missing: what the pantry lacks for a recipe. Nothing is saved."""

    ingredient: IngredientRead
    quantity: Decimal | None  # to buy, in `unit`; None: any amount ("to taste")
    unit: Unit | None


class AddFromRecipe(BaseModel):
    """POST /api/me/shopping-list-items/from-recipe/{recipe_id}."""

    # How many servings to shop for. Default: the recipe's own number.
    servings: Annotated[int, Field(ge=1, le=50)] | None = None
    # Only these of the missing ingredients (the ones the user kept in the preview). Default: all.
    ingredient_ids: list[uuid.UUID] | None = None
    swaps: SwapChoices = {}


class PurchaseRequest(BaseModel):
    """POST /api/me/shopping-list-items/purchase: the items the user ticked off."""

    item_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=200)]
    # Also add them to the pantry. Items with no amount can't be, and are only marked bought.
    add_to_pantry: bool = True


class PurchaseResult(BaseModel):
    items: list[ShoppingListItemRead]  # the items now marked bought
    pantry_items: list[PantryItemRead]  # pantry items created or increased
