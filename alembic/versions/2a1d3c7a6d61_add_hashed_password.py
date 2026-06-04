"""add_hashed_password

Revision ID: 2a1d3c7a6d61
Revises: 98522f38e8f2
Create Date: 2026-06-03 09:27:25.827610

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2a1d3c7a6d61'
down_revision: Union[str, Sequence[str], None] = '98522f38e8f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
