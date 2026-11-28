import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.ingredient import Ingredient


class PantryItem(Base):
    __tablename__ = "pantry_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pantry_items_quantity_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    unit: Mapped[str] = mapped_column(String(32))  # a Unit value (app/recipes/units.py)
    expiration_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # The standard ingredient this item is, if the user picked one. Recipe matching only sees
    # linked items. SET NULL: deleting an ingredient keeps the pantry item, unlinked.
    ingredient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingredients.id", ondelete="SET NULL", name="fk_pantry_items_ingredient_id"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    ingredient: Mapped[Ingredient | None] = relationship(lazy="joined")


# One row per (user, name, unit, expiration date). Adding a matching item increases its quantity
# instead (see routers/pantry_item.py). The name is compared case-insensitively, and NULLS NOT
# DISTINCT makes two items without an expiration date count as the same item.
Index(
    "uq_pantry_items_user_name_unit_expiry",
    PantryItem.user_id,
    func.lower(PantryItem.name),
    PantryItem.unit,
    PantryItem.expiration_date,
    unique=True,
    postgresql_nulls_not_distinct=True,
)
