import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, Numeric, String, Uuid, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Contains(StrEnum):
    """What an ingredient contains, for dietary checks. Allowed values for Ingredient.contains.

    Checked in code, not by the database. Which restriction forbids which value is decided in
    app/recipes/diet.py, so add a rule there when you add one here.
    """

    MEAT = "meat"  # red meat that isn't pork (beef, lamb, ...)
    POULTRY = "poultry"
    PORK = "pork"
    FISH = "fish"
    SHELLFISH = "shellfish"
    DAIRY = "dairy"
    EGG = "egg"
    HONEY = "honey"
    GLUTEN = "gluten"
    NUTS = "nuts"
    ALCOHOL = "alcohol"


class Ingredient(Base):
    """One standard ingredient that recipes use and pantry items can link to, e.g. "egg"."""

    __tablename__ = "ingredients"
    __table_args__ = (
        CheckConstraint("piece_grams > 0", name="ck_ingredients_piece_grams_positive"),
        CheckConstraint("tsp_grams > 0", name="ck_ingredients_tsp_grams_positive"),
        CheckConstraint("shelf_life_days > 0", name="ck_ingredients_shelf_life_days_positive"),
        CheckConstraint("weekly_use > 0", name="ck_ingredients_weekly_use_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Stable lowercase id used by seed files and imports, e.g. "olive_oil".
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    # Language code -> name, e.g. {"en": "Egg", "he": "ביצה", "ar": "بيضة"}. "en" is always present.
    name: Mapped[dict[str, str]] = mapped_column(JSONB)
    # The Unit (app/recipes/units.py) the pantry form suggests for this ingredient.
    default_unit: Mapped[str] = mapped_column(String(8))
    # About how much one piece weighs as bought, e.g. 150 for an onion. Recipes count pieces and shops
    # sell by weight; this converts between them. A "piece" is what recipes count: a garlic clove, a
    # celery stalk. None if the ingredient isn't counted, or is only counted (eggs).
    piece_grams: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    # About how much a level teaspoon (5 ml) weighs, e.g. 7 for honey. For what recipes measure in
    # spoons and shops sell by weight. None if recipes don't need it.
    tsp_grams: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    # About how many days it keeps at home as normally stored, e.g. 7 for milk. Only for fresh food;
    # None for what keeps for months, which gets no estimate (app/recipes/shelf_life.py).
    shelf_life_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # About how much of it a household uses in a week, in default_unit. None if we can't say.
    weekly_use: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    # Contains values, e.g. ["dairy"]. Empty for plain ingredients.
    contains: Mapped[list[str]] = mapped_column(ARRAY(String(16)), default=list, server_default="{}")
    # Basics most kitchens have (salt, oil, ...): assumed available, so never counted as missing.
    is_staple: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<Ingredient {self.slug}>"
