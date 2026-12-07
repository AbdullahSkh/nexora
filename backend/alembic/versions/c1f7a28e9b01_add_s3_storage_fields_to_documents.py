"""Add S3 and MinIO storage fields to documents and document_versions

Revision ID: c1f7a28e9b01
Revises: 85a459a113d1
Create Date: 2026-11-09 01:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1f7a28e9b01'
down_revision: Union[str, Sequence[str], None] = '85a459a113d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add columns to documents table
    op.add_column('documents', sa.Column('file_key', sa.String(length=512), nullable=True))
    op.add_column('documents', sa.Column('file_name', sa.String(length=255), nullable=True))
    op.add_column('documents', sa.Column('file_size', sa.Integer(), nullable=True))
    op.add_column('documents', sa.Column('mime_type', sa.String(length=100), nullable=True))
    op.add_column('documents', sa.Column('s3_bucket', sa.String(length=100), nullable=True))

    # Add columns to document_versions table
    op.add_column('document_versions', sa.Column('file_key', sa.String(length=512), nullable=True))
    op.add_column('document_versions', sa.Column('file_name', sa.String(length=255), nullable=True))
    op.add_column('document_versions', sa.Column('file_size', sa.Integer(), nullable=True))
    op.add_column('document_versions', sa.Column('mime_type', sa.String(length=100), nullable=True))
    op.add_column('document_versions', sa.Column('s3_bucket', sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column('document_versions', 's3_bucket')
    op.drop_column('document_versions', 'mime_type')
    op.drop_column('document_versions', 'file_size')
    op.drop_column('document_versions', 'file_name')
    op.drop_column('document_versions', 'file_key')

    op.drop_column('documents', 's3_bucket')
    op.drop_column('documents', 'mime_type')
    op.drop_column('documents', 'file_size')
    op.drop_column('documents', 'file_name')
    op.drop_column('documents', 'file_key')

