"""ingredient tsp grams

Revision ID: c7d1f4a8e2b9
Revises: b4e8c2d7f1a6
Create Date: 2026-12-17 08:22:10.346588

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7d1f4a8e2b9'
down_revision: Union[str, Sequence[str], None] = 'b4e8c2d7f1a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('ingredients', sa.Column('tsp_grams', sa.Numeric(precision=10, scale=3), nullable=True))
    op.create_check_constraint('ck_ingredients_tsp_grams_positive', 'ingredients', 'tsp_grams > 0')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_ingredients_tsp_grams_positive', 'ingredients', type_='check')
    op.drop_column('ingredients', 'tsp_grams')
