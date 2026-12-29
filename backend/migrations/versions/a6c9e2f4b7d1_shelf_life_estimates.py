"""shelf life estimates

Revision ID: a6c9e2f4b7d1
Revises: d8e3a5c1f9b2
Create Date: 2026-12-29 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6c9e2f4b7d1'
down_revision: Union[str, Sequence[str], None] = 'd8e3a5c1f9b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEX = 'uq_pantry_items_user_name_unit_expiry'

# Rows that are the same item once spoils_on is gone, and the one to keep.
_DUPLICATES = """
    SELECT id,
           first_value(id) OVER (
               PARTITION BY user_id, lower(name), unit, expiration_date
               ORDER BY ingredient_id NULLS LAST, barcode NULLS LAST, id
           ) AS keep_id
    FROM pantry_items
"""


def _create_index(*extra: str) -> None:
    op.create_index(
        _INDEX,
        'pantry_items',
        ['user_id', sa.literal_column('lower(name)'), 'unit', 'expiration_date', *extra],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )


def upgrade() -> None:
    """Upgrade schema. Run the seed afterwards to fill in the ingredients' numbers."""
    op.add_column('ingredients', sa.Column('shelf_life_days', sa.Integer(), nullable=True))
    op.add_column('ingredients', sa.Column('weekly_use', sa.Numeric(precision=10, scale=3), nullable=True))
    op.create_check_constraint('ck_ingredients_shelf_life_days_positive', 'ingredients', 'shelf_life_days > 0')
    op.create_check_constraint('ck_ingredients_weekly_use_positive', 'ingredients', 'weekly_use > 0')

    op.add_column('pantry_items', sa.Column('spoils_on', sa.Date(), nullable=True))
    op.add_column('pantry_items', sa.Column('clear_by', sa.Date(), nullable=True))
    op.drop_index(_INDEX, table_name='pantry_items')
    _create_index('spoils_on')


def downgrade() -> None:
    """Downgrade schema. Items bought on different days are merged back into one row."""
    op.drop_index(_INDEX, table_name='pantry_items')
    op.execute(f"""
        UPDATE pantry_items AS p
        SET quantity = totals.total
        FROM (
            SELECT d.keep_id, sum(pi.quantity) AS total
            FROM ({_DUPLICATES}) AS d
            JOIN pantry_items AS pi ON pi.id = d.id
            GROUP BY d.keep_id
            HAVING count(*) > 1
        ) AS totals
        WHERE p.id = totals.keep_id
    """)
    op.execute(f"""
        DELETE FROM pantry_items AS p
        USING ({_DUPLICATES}) AS d
        WHERE p.id = d.id AND d.id <> d.keep_id
    """)
    op.drop_column('pantry_items', 'clear_by')
    op.drop_column('pantry_items', 'spoils_on')
    _create_index()

    op.drop_constraint('ck_ingredients_weekly_use_positive', 'ingredients', type_='check')
    op.drop_constraint('ck_ingredients_shelf_life_days_positive', 'ingredients', type_='check')
    op.drop_column('ingredients', 'weekly_use')
    op.drop_column('ingredients', 'shelf_life_days')
