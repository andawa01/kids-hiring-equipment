"""add sort_order to equipment, packages and transport providers

Revision ID: 0003
Revises: 9319a6444f6b
Create Date: 2026-12-05 09:00:00.000000
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "9319a6444f6b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("equipment", "packages", "transport_providers"):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    for table in ("transport_providers", "packages", "equipment"):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_column("sort_order")
