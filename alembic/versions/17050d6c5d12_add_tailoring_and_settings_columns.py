"""add_tailoring_and_settings_columns

Revision ID: 17050d6c5d12
Revises: 2a1d3c7a6d61
Create Date: 2026-06-04 03:22:03.512261

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '17050d6c5d12'
down_revision: Union[str, Sequence[str], None] = '2a1d3c7a6d61'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
