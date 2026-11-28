"""pantry items: convert free-text units to the fixed Unit list

Revision ID: d2a7c9e41f05
Revises: c4d1e8a2f7b3
Create Date: 2026-11-28 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2a7c9e41f05'
down_revision: Union[str, Sequence[str], None] = 'c4d1e8a2f7b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Written-out spellings (lowercased, trimmed) -> Unit value. Copied here rather than imported,
# so this migration keeps working if app/recipes/units.py changes later.
_SPELLINGS = {
    'g': ['g', 'gr', 'gram', 'grams', 'גרם', 'גר', 'غ', 'غرام', 'جرام', 'غم'],
    'kg': ['kg', 'kgs', 'kilo', 'kilos', 'kilogram', 'kilograms', 'ק"ג', 'קג', 'קילו', 'كغ', 'كيلو', 'كجم'],
    'ml': ['ml', 'milliliter', 'millilitre', 'מ"ל', 'מל', 'مل', 'ملل'],
    'l': ['l', 'lt', 'liter', 'litre', 'liters', 'litres', 'ליטר', 'ל', 'لتر'],
    'tsp': ['tsp', 'teaspoon', 'teaspoons', 'כפית', 'כפיות', 'ملعقة صغيرة'],
    'tbsp': ['tbsp', 'tablespoon', 'tablespoons', 'כף', 'כפות', 'ملعقة كبيرة'],
    'cup': ['cup', 'cups', 'כוס', 'כוסות', 'كوب', 'أكواب'],
    'pcs': ['pcs', 'pc', 'piece', 'pieces', 'unit', 'units', 'x', "יח'", 'יח', 'יחידה', 'יחידות',
            'حبة', 'حبات', 'قطعة', 'قطع'],
}
_TO_UNIT = {spelling: unit for unit, spellings in _SPELLINGS.items() for spelling in spellings}
_FALLBACK = 'pcs'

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
    conn = op.get_bind()
    # Converting can make two items identical ("1 Kg rice" and "1 kg rice"), which the unique
    # index would reject halfway through, so drop it, convert, merge, and recreate it.
    op.drop_index('uq_pantry_items_user_name_unit_expiry', table_name='pantry_items')

    rows = conn.execute(sa.text("SELECT id, name, unit FROM pantry_items")).all()
    for item_id, name, unit in rows:
        new_unit = _TO_UNIT.get(unit.strip().lower())
        if new_unit is None:
            new_unit = _FALLBACK
            print(f"  pantry item {name!r} ({item_id}): unknown unit {unit!r}, set to {_FALLBACK!r}")
        if new_unit != unit:
            conn.execute(sa.text("UPDATE pantry_items SET unit = :u WHERE id = :id"), {"u": new_unit, "id": item_id})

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
    """Nothing to undo: the converted units are still valid free text."""
