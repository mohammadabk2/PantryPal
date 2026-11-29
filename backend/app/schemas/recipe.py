import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.models import DietaryRestriction
from app.recipes.pantry_match import Status
from app.recipes.units import Unit


class IngredientRead(BaseModel):
    id: uuid.UUID
    slug: str
    name: str  # in the requested language
    default_unit: Unit


class RecipeSummary(BaseModel):
    """One recipe in GET /api/recipes."""

    id: uuid.UUID
    slug: str
    title: str
    servings: int
    total_minutes: int
    image_url: str | None
    tags: list[str]
    # Which of the user's restrictions the recipe breaks. Empty means it fits their diet.
    broken_restrictions: list[DietaryRestriction]
    # Names of optional ingredients the user's diet rules out. Not in the recipe's `ingredients`.
    leave_out: list[str]


class RecipeIngredientRead(BaseModel):
    ingredient: IngredientRead
    quantity: Decimal | None  # None means "to taste"
    unit: Unit | None
    optional: bool
    note: str | None
    # Compared with the logged-in user's pantry.
    status: Status
    missing_quantity: Decimal | None  # for not_enough: how much more is needed, in `unit`
    expires_on: date | None  # soonest expiry of the matching pantry items


class RecipeRating(BaseModel):
    average: float | None
    count: int
    mine: int | None


class RecipeDetail(RecipeSummary):
    """GET /api/recipes/{id}."""

    steps: list[str]
    ingredients: list[RecipeIngredientRead]
    rating: RecipeRating


class RatingUpdate(BaseModel):
    rating: Annotated[int, Field(ge=1, le=5)]
