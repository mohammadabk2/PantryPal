"""real ingredient prices

Removes the hand-made price estimates. Ingredients have no price until python -m app.prices
works them out from the supermarkets' prices.

Revision ID: e2b7d5a9c3f8
Revises: a6c9e2f4b7d1
Create Date: 2026-12-29 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e2b7d5a9c3f8'
down_revision: Union[str, Sequence[str], None] = 'a6c9e2f4b7d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("DELETE FROM ingredient_prices WHERE source = 'curated'")
    op.alter_column('ingredient_prices', 'source', server_default='supermarkets')


def downgrade() -> None:
    """Downgrade schema. The older seed puts the estimates back."""
    op.alter_column('ingredient_prices', 'source', server_default='curated')
