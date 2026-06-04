"""add missing user profile columns

Revision ID: f5dc66dff217
Revises: 17050d6c5d12
Create Date: 2026-06-04 15:07:47.494982

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f5dc66dff217'
down_revision: Union[str, Sequence[str], None] = '17050d6c5d12'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('user_profiles', sa.Column('accepted_roles', sa.JSON(), nullable=True))
    op.add_column('user_profiles', sa.Column('rejected_keywords', sa.JSON(), nullable=True))
    op.add_column('user_profiles', sa.Column('max_experience_years', sa.Integer(), nullable=True))
    op.add_column('user_profiles', sa.Column('master_resume_path', sa.String(length=500), nullable=True))
    op.add_column('user_profiles', sa.Column('resume_text', sa.Text(), nullable=True))
    op.add_column('user_profiles', sa.Column('skills', sa.JSON(), nullable=True))
    op.add_column('user_profiles', sa.Column('projects', sa.JSON(), nullable=True))
    op.add_column('user_profiles', sa.Column('education', sa.JSON(), nullable=True))
    op.add_column('user_profiles', sa.Column('achievements', sa.JSON(), nullable=True))
    op.add_column('user_profiles', sa.Column('qdrant_collection_id', sa.String(length=255), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('user_profiles', 'qdrant_collection_id')
    op.drop_column('user_profiles', 'achievements')
    op.drop_column('user_profiles', 'education')
    op.drop_column('user_profiles', 'projects')
    op.drop_column('user_profiles', 'skills')
    op.drop_column('user_profiles', 'resume_text')
    op.drop_column('user_profiles', 'master_resume_path')
    op.drop_column('user_profiles', 'max_experience_years')
    op.drop_column('user_profiles', 'rejected_keywords')
    op.drop_column('user_profiles', 'accepted_roles')
