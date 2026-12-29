"""ingredient prices

Revision ID: f7b2c8d4a1e3
Revises: e5f1a3b7c902
Create Date: 2026-12-15 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f7b2c8d4a1e3'
down_revision: Union[str, Sequence[str], None] = 'e5f1a3b7c902'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('ingredient_prices',
    sa.Column('ingredient_id', sa.Uuid(), nullable=False),
    sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('unit', sa.String(length=8), nullable=False),
    sa.Column('source', sa.String(length=100), server_default='curated', nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('price >= 0', name='ck_ingredient_prices_price_non_negative'),
    sa.ForeignKeyConstraint(['ingredient_id'], ['ingredients.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('ingredient_id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('ingredient_prices')
