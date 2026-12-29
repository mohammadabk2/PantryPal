import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CookHistory(Base):
    """One "I made this": a user cooked a recipe, and how that changed their feature weights.

    weight_change is what learning actually applied (after the min/max limits), so a later low
    rating of the recipe can undo exactly that change (see app/recommendations/learning.py).
    """

    __tablename__ = "cook_history"
    __table_args__ = (
        CheckConstraint("servings > 0", name="ck_cook_history_servings_positive"),
        # Finding a user's latest cook of a recipe, for undoing it after a low rating.
        Index("ix_cook_history_user_recipe_cooked_at", "user_id", "recipe_id", "cooked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    servings: Mapped[int] = mapped_column(Integer)
    # Set in Python rather than by now(), which is the same for a whole transaction: two cooks in
    # one transaction (e.g. in tests) must still be told apart by time.
    cooked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), server_default=func.now()
    )
    # Feature value -> how much that cook moved the user's weight, e.g. {"expiring": 0.06}.
    # Empty when nothing was learned (e.g. no other recipe to compare with).
    weight_change: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict, server_default="{}")
    # True once a low rating has undone weight_change. Each cook is undone at most once.
    reverted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    def __repr__(self) -> str:
        return f"<CookHistory {self.recipe_id} by {self.user_id}>"
