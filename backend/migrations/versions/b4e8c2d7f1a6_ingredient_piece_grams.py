"""ingredient piece grams

Revision ID: b4e8c2d7f1a6
Revises: a9d3f6b1c8e4
Create Date: 2026-12-17 08:19:01.460188

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4e8c2d7f1a6'
down_revision: Union[str, Sequence[str], None] = 'a9d3f6b1c8e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('ingredients', sa.Column('piece_grams', sa.Numeric(precision=10, scale=3), nullable=True))
    op.create_check_constraint('ck_ingredients_piece_grams_positive', 'ingredients', 'piece_grams > 0')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_ingredients_piece_grams_positive', 'ingredients', type_='check')
    op.drop_column('ingredients', 'piece_grams')
