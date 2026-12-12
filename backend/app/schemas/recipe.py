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


class SwapOptionRead(BaseModel):
    """A substitute for one ingredient, with the amount to use instead."""

    ingredient: IngredientRead
    quantity: Decimal | None  # None when the original is "to taste"
    unit: Unit | None
    note: str | None  # how to use it, in the requested language


class IngredientSwapsRead(BaseModel):
    """A recipe ingredient that breaks the user's diet, and what can replace it."""

    ingredient: IngredientRead
    quantity: Decimal | None  # as the recipe has it
    unit: Unit | None
    breaks: list[DietaryRestriction]
    options: list[SwapOptionRead]  # best first; empty when nothing fits


class RecipeSwaps(BaseModel):
    """GET /api/recipes/{id}/swaps. Suggestions only: the recipe itself isn't changed."""

    recipe_id: uuid.UUID
    restrictions: list[DietaryRestriction]  # the user's
    ingredients: list[IngredientSwapsRead]  # in recipe order
    # The recipe checked again with the chosen (else first) option of each ingredient.
    fits_with_swaps: bool
    still_broken: list[DietaryRestriction]
