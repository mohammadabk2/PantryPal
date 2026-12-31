import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.ingredient import Ingredient
from app.recipes.shelf_life import Review, review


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
    # Estimates for fresh food with no expiration_date (app/recipes/shelf_life.py): the last day it's
    # probably good, and the day it's probably gone (spoiled or used up). Both set or both None.
    # Keeping an item longer only moves clear_by.
    spoils_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    clear_by: Mapped[date | None] = mapped_column(Date, nullable=True)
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

    @property
    def review(self) -> Review | None:
        """Set when the item is probably gone and the user should confirm or keep it."""
        return review(self.spoils_on, self.clear_by, date.today())

    @property
    def use_by(self) -> date | None:
        """The date recipes go by: the user's own if there is one, else the estimate.

        In the past for an item waiting for review, so it doesn't count until the user keeps it.
        """
        if self.expiration_date is not None or self.spoils_on is None or self.clear_by is None:
            return self.expiration_date
        return self.clear_by if self.review else max(self.spoils_on, self.clear_by)


# One row per (user, name, unit, expiration date, estimated spoil date). Fresh food bought on
# different days therefore stays separate, each with its own estimate. Adding a matching item increases its quantity
# instead (see routers/pantry_item.py). The name is compared case-insensitively, and NULLS NOT
# DISTINCT makes two items without an expiration date count as the same item.
Index(
    "uq_pantry_items_user_name_unit_expiry",
    PantryItem.user_id,
    func.lower(PantryItem.name),
    PantryItem.unit,
    PantryItem.expiration_date,
    PantryItem.spoils_on,
    unique=True,
    postgresql_nulls_not_distinct=True,
)
