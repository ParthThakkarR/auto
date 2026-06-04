"""add_hashed_password

Revision ID: 98522f38e8f2
Revises: 0a7cca1cd800
Create Date: 2026-06-03 01:41:39.441341

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '98522f38e8f2'
down_revision: Union[str, Sequence[str], None] = '0a7cca1cd800'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
