import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.product import Product


class Chain(StrEnum):
    """Supermarket chains we have prices for. Allowed values for Price.chain.

    Checked in code, not by the database, so adding a chain needs no migration.
    """

    RAMI_LEVY = "rami_levy"
    SHUFERSAL = "shufersal"


class Price(Base):
    """What a product costs now in one chain. A new price replaces the old one; no history is kept."""

    __tablename__ = "prices"
    __table_args__ = (
        # One current price per product and chain. Starts with product_id, so it also serves as
        # the index for finding a product's prices.
        UniqueConstraint("product_id", "chain", name="uq_prices_product_id_chain"),
        CheckConstraint("price > 0", name="ck_prices_price_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    chain: Mapped[str] = mapped_column(String(32))  # a Chain value
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # ILS, for one package

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # How fresh the price is. onupdate doesn't run in INSERT ... ON CONFLICT DO UPDATE: set it there.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    product: Mapped["Product"] = relationship(back_populates="prices")

    def __repr__(self) -> str:
        return f"<Price {self.chain} {self.price}>"
