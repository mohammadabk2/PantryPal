import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class IngredientPrice(Base):
    """A representative price for one ingredient, used by the recommender's cost factor.

    One row per ingredient: `price` is in ILS for one `unit` of it (e.g. 6.00 per "l" of milk).
    Curated for now (source "curated"); later a loader can derive these from scraped product
    prices. An ingredient with no row here contributes no cost, so coverage can grow over time.
    """

    __tablename__ = "ingredient_prices"
    __table_args__ = (CheckConstraint("price >= 0", name="ck_ingredient_prices_price_non_negative"),)

    # Rows are deleted automatically when the ingredient is deleted.
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ingredients.id", ondelete="CASCADE"), primary_key=True
    )
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # ILS, per one `unit`
    unit: Mapped[str] = mapped_column(String(8))  # a Unit value; `price` is the cost of one of these
    source: Mapped[str] = mapped_column(String(100), default="curated", server_default="curated")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
