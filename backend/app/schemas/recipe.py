import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.models import DietaryRestriction, Feature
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
    expires_on_estimated: bool  # expires_on is our guess, not a date the user entered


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
    # The user's pantry compared with this amount, plus any more of the same ingredient the recipe
    # needs. Same meaning as in RecipeIngredientRead.
    status: Status
    missing_quantity: Decimal | None
    expires_on: date | None
    expires_on_estimated: bool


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


# The user's picks: original ingredient slug -> substitute slug. Ingredients that break the user's
# diet and aren't here use their first substitute; the original's own slug
# keeps it ("egg": "egg"); any other pick that isn't offered is ignored.
SwapChoices = Annotated[dict[str, str], Field(max_length=100)]


class CookRequest(BaseModel):
    """Body of POST /api/me/recipes/{id}/cook ("I made this recipe")."""

    # How many servings the user made. The recipe's amounts are scaled to this.
    servings: Annotated[int, Field(ge=1, le=50)]
    swaps: SwapChoices = {}


class CookedPantryItem(BaseModel):
    """One pantry item that cooking took food from."""

    id: uuid.UUID
    name: str
    unit: Unit  # the item's own unit; `used` and `left` are in it
    used: Decimal  # how much was taken
    left: Decimal  # what remains; 0 means the item ran out and was removed


class NotTakenIngredient(BaseModel):
    """Part of a recipe ingredient the pantry didn't have, so nothing was taken for it."""

    ingredient: IngredientRead
    quantity: Decimal  # how much is missing, scaled to the servings made
    unit: Unit  # the recipe's unit


class CookResult(BaseModel):
    """Response of POST /api/me/recipes/{id}/cook."""

    recipe_id: uuid.UUID
    servings: int
    # Only the items that changed. Empty if the pantry had none of the ingredients.
    pantry_items: list[CookedPantryItem]
    # Missing from the pantry, not enough of it, or in units that can't be compared.
    not_taken: list[NotTakenIngredient]
    # How this cook moved the user's feature weights (see app/recommendations/learning.py).
    # Only the factors that moved; empty if nothing was learned.
    learned: dict[Feature, float] = {}


class RecipeScore(BaseModel):
    """Why a recipe was recommended: the total, and what each factor added (negative if it lowered it)."""

    total: float
    contributions: dict[Feature, float]


class RecipeRecommendation(RecipeSummary):
    """One recipe in GET /api/recipes/recommendations, ranked by the user's personalized score."""

    score: RecipeScore
    # ILS to buy the ingredients the pantry is missing, at supermarket prices. 0 if nothing to buy;
    # null if any of them has no known price.
    estimated_cost: float | None
