"""The shape of the seed files, checked before anything is written."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.models import Contains
from app.recipes.units import Unit

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=64)]
Tag = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=64)]
LANGUAGES = ("en", "he", "ar")


def _check_languages(value: dict) -> dict:
    missing = [lang for lang in LANGUAGES if not value.get(lang)]
    if missing:
        raise ValueError(f"missing languages: {', '.join(missing)}")
    return value


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IngredientSeed(Strict):
    slug: Slug
    name: dict[str, str]
    default_unit: Unit
    piece_grams: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)] | None = None
    tsp_grams: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)] | None = None
    # Fresh food only: about how long it keeps, and how much of it (in default_unit) a household uses a week.
    shelf_life_days: Annotated[int, Field(gt=0)] | None = None
    weekly_use: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)] | None = None
    contains: list[Contains] = []
    is_staple: bool = False

    _languages = field_validator("name")(_check_languages)

    @model_validator(mode="after")
    def weekly_use_needs_shelf_life(self) -> "IngredientSeed":
        if self.weekly_use is not None and self.shelf_life_days is None:
            raise ValueError("weekly_use is only used together with shelf_life_days")
        return self


class IngredientPriceSeed(Strict):
    """ingredient_prices.json: a representative price for one ingredient (ILS per `unit`)."""

    ingredient: Slug
    price: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
    unit: Unit


class RecipeIngredientSeed(Strict):
    slug: Slug
    quantity: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)] | None = None
    unit: Unit | None = None
    optional: bool = False
    note: dict[str, str] | None = None

    @model_validator(mode="after")
    def quantity_and_unit_together(self) -> "RecipeIngredientSeed":
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("give both quantity and unit, or neither")
        if self.note is not None:
            _check_languages(self.note)
        return self


class RecipeSeed(Strict):
    slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=100)]
    title: dict[str, str]
    servings: Annotated[int, Field(gt=0)]
    total_minutes: Annotated[int, Field(gt=0)]
    tags: list[Tag]
    ingredients: Annotated[list[RecipeIngredientSeed], Field(min_length=1)]
    steps: dict[str, list[str]]
    image_url: str | None = None

    _title_languages = field_validator("title")(_check_languages)

    @field_validator("steps")
    @classmethod
    def steps_in_every_language(cls, steps: dict[str, list[str]]) -> dict[str, list[str]]:
        _check_languages(steps)
        counts = {lang: len(steps[lang]) for lang in LANGUAGES}
        if len(set(counts.values())) != 1:
            raise ValueError(f"every language needs the same number of steps, got {counts}")
        return steps

    @field_validator("ingredients")
    @classmethod
    def no_repeated_ingredient(cls, items: list[RecipeIngredientSeed]) -> list[RecipeIngredientSeed]:
        slugs = [i.slug for i in items]
        repeated = {s for s in slugs if slugs.count(s) > 1}
        if repeated:
            raise ValueError(f"ingredient listed twice: {', '.join(sorted(repeated))}")
        return items


class SwapAmount(Strict):
    quantity: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)]
    unit: Unit


class SwapSeed(Strict):
    """One substitute. Amount: the same as the recipe's (default), `ratio` times it in the same
    unit, or `use` for every `per` of the original when the unit changes (1 egg -> 7 g flaxseed)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    with_: Annotated[Slug, Field(alias="with")]
    ratio: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)] | None = None
    per: SwapAmount | None = None
    use: SwapAmount | None = None
    note: dict[str, str] | None = None

    @model_validator(mode="after")
    def one_way_to_give_the_amount(self) -> "SwapSeed":
        if (self.per is None) != (self.use is None):
            raise ValueError("give both per and use, or neither")
        if self.ratio is not None and self.per is not None:
            raise ValueError("give ratio or per/use, not both")
        if self.note is not None:
            _check_languages(self.note)
        return self


class IngredientSwapsSeed(Strict):
    """ingredient_swaps.json: the substitutes for one ingredient, best first."""

    ingredient: Slug
    swaps: Annotated[list[SwapSeed], Field(min_length=1)]

    @field_validator("swaps")
    @classmethod
    def no_repeated_swap(cls, swaps: list[SwapSeed]) -> list[SwapSeed]:
        slugs = [s.with_ for s in swaps]
        repeated = {s for s in slugs if slugs.count(s) > 1}
        if repeated:
            raise ValueError(f"swap listed twice: {', '.join(sorted(repeated))}")
        return swaps

    @model_validator(mode="after")
    def not_itself(self) -> "IngredientSwapsSeed":
        if any(s.with_ == self.ingredient for s in self.swaps):
            raise ValueError(f"{self.ingredient} can't be swapped with itself")
        return self
