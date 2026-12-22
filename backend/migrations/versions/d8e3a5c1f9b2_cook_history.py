"""cook history

Revision ID: d8e3a5c1f9b2
Revises: c7d1f4a8e2b9
Create Date: 2026-12-22 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'd8e3a5c1f9b2'
down_revision: Union[str, Sequence[str], None] = 'c7d1f4a8e2b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('cook_history',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('recipe_id', sa.Uuid(), nullable=False),
    sa.Column('servings', sa.Integer(), nullable=False),
    sa.Column('cooked_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('weight_change', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('reverted', sa.Boolean(), server_default='false', nullable=False),
    sa.CheckConstraint('servings > 0', name='ck_cook_history_servings_positive'),
    sa.ForeignKeyConstraint(['recipe_id'], ['recipes.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_cook_history_user_recipe_cooked_at', 'cook_history', ['user_id', 'recipe_id', 'cooked_at'], unique=False)
    op.create_index(op.f('ix_cook_history_recipe_id'), 'cook_history', ['recipe_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_cook_history_recipe_id'), table_name='cook_history')
    op.drop_index('ix_cook_history_user_recipe_cooked_at', table_name='cook_history')
    op.drop_table('cook_history')
