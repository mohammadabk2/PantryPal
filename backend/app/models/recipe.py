import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.ingredient import Ingredient


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        CheckConstraint("servings > 0", name="ck_recipes_servings_positive"),
        CheckConstraint("total_minutes > 0", name="ck_recipes_total_minutes_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Stable id used by seed files and imports, so loading them again updates instead of duplicating.
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    # Language code -> text. "en" is always present; the API falls back to it.
    title: Mapped[dict[str, str]] = mapped_column(JSONB)
    # Language code -> list of steps, in order.
    steps: Mapped[dict[str, list[str]]] = mapped_column(JSONB)
    servings: Mapped[int] = mapped_column(Integer)
    total_minutes: Mapped[int] = mapped_column(Integer)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Where the recipe came from: "pantrypal" for our seed file, or the name of an imported dataset.
    source: Mapped[str] = mapped_column(String(100), default="pantrypal", server_default="pantrypal")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", order_by="RecipeIngredient.position"
    )
    tags: Mapped[list["RecipeTag"]] = relationship(cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Recipe {self.slug}>"


class RecipeIngredient(Base):
    """One line of a recipe's ingredient list."""

    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_recipe_ingredients_quantity_positive"),
        # Either both are set ("2 tbsp") or neither ("salt, to taste").
        CheckConstraint("(quantity IS NULL) = (unit IS NULL)", name="ck_recipe_ingredients_quantity_unit_together"),
    )

    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True)
    # RESTRICT: an ingredient that recipes use can't be deleted.
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ingredients.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer)  # display order, from 0
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(8), nullable=True)  # a Unit value
    # Optional ingredients don't count as missing, but dietary checks do look at them (see diet.py).
    optional: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Language code -> short note, e.g. {"en": "finely chopped"}.
    note: Mapped[dict[str, str] | None] = mapped_column(JSONB, nullable=True)

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")
    ingredient: Mapped[Ingredient] = relationship(lazy="joined")


class RecipeTag(Base):
    """A tag on a recipe. Same lowercase tags as user_tag_weights (see app/recommendations/tags.py)."""

    __tablename__ = "recipe_tags"

    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True)
    tag: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)


class RecipeRating(Base):
    """A user's 1–5 star rating of a recipe. Used by the recommender's rating factor."""

    __tablename__ = "recipe_ratings"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_recipe_ratings_rating_range"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    rating: Mapped[int] = mapped_column(Integer)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
