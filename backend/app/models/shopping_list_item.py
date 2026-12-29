import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.ingredient import Ingredient


class ShoppingListItem(Base):
    """One line of a user's shopping list: typed by the user, or added for a recipe's missing ingredients."""

    __tablename__ = "shopping_list_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_shopping_list_items_quantity_positive"),
        # Either both are set ("500 g") or neither ("bread", any amount).
        CheckConstraint(
            "(quantity IS NULL) = (unit IS NULL)", name="ck_shopping_list_items_quantity_unit_together"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # For items added from a recipe: the ingredient's name in the language the app showed then.
    name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(8), nullable=True)  # a Unit value (app/recipes/units.py)
    # The standard ingredient this is, if known. Lines of the same ingredient are merged, and a
    # bought item goes into the pantry already linked. SET NULL: deleting an ingredient keeps the line.
    ingredient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingredients.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Ticked off in the shop. Bought lines stay until the user clears them.
    purchased: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    purchased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    ingredient: Mapped[Ingredient | None] = relationship(lazy="joined")

    def __repr__(self) -> str:
        return f"<ShoppingListItem {self.name!r}>"
