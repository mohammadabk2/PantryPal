"""pantry items: timestamps and one row per user/name/unit/expiry

Revision ID: c4d1e8a2f7b3
Revises: b60fec19f215
Create Date: 2026-11-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d1e8a2f7b3'
down_revision: Union[str, Sequence[str], None] = 'b60fec19f215'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Groups rows that the new unique index treats as the same item, and picks one row to keep.
_DUPLICATES = """
    SELECT id,
           first_value(id) OVER (
               PARTITION BY user_id, lower(name), unit, expiration_date
               ORDER BY barcode NULLS LAST, id
           ) AS keep_id
    FROM pantry_items
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('pantry_items', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.add_column('pantry_items', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))

    # Merge rows that would break the unique index: add their quantities into the kept row,
    # then delete the rest. (Before this, "Milk" and "milk" could be two separate items.)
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

    op.create_index(
        'uq_pantry_items_user_name_unit_expiry',
        'pantry_items',
        ['user_id', sa.literal_column('lower(name)'), 'unit', 'expiration_date'],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    """Downgrade schema. Merged duplicate rows are not restored."""
    op.drop_index('uq_pantry_items_user_name_unit_expiry', table_name='pantry_items')
    op.drop_column('pantry_items', 'updated_at')
    op.drop_column('pantry_items', 'created_at')
