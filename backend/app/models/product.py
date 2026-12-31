import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.ingredient import Ingredient
from app.models.price import Price


class Product(Base):
    """A product sold in supermarkets, identified by its barcode. Shared by all chains and users."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_products_quantity_positive"),
        # Either both are set ("1 l") or neither (package size unknown).
        CheckConstraint("(quantity IS NULL) = (unit IS NULL)", name="ck_products_quantity_unit_together"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Text, not a number: barcodes can start with 0. A chain's own code for loose produce isn't a
    # real barcode, so it's stored with the chain, "rami_levy:7290000000107" (app/prices/loader.py).
    barcode: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))  # as the chain writes it, so usually Hebrew
    # How much one package holds, e.g. 1 l of milk. Needed to turn a price into a recipe's cost.
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(8), nullable=True)  # a Unit value (app/recipes/units.py)
    # The standard ingredient this product is, if known. Set from the name by app/prices/linker.py.
    # SET NULL: deleting an ingredient keeps the product and its prices, unlinked.
    ingredient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingredients.id", ondelete="SET NULL"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    ingredient: Mapped[Ingredient | None] = relationship()
    # At most one per chain. passive_deletes: the database's cascade deletes them.
    prices: Mapped[list[Price]] = relationship(
        back_populates="product", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<Product {self.barcode} {self.name!r}>"
