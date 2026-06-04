"""add_missing_columns

Revision ID: 53e15c436a0e
Revises: f5dc66dff217
Create Date: 2026-06-05 00:23:26.758640

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '53e15c436a0e'
down_revision: Union[str, Sequence[str], None] = 'f5dc66dff217'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
