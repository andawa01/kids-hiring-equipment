"""add promo codes to offers and bookings

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05 20:00:00.000000
"""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("offers", schema=None) as batch_op:
        batch_op.add_column(sa.Column("code", sa.String(32), nullable=True))
        batch_op.create_unique_constraint("uq_offers_code", ["code"])
    with op.batch_alter_table("bookings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("promo_code", sa.String(32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("bookings", schema=None) as batch_op:
        batch_op.drop_column("promo_code")
    with op.batch_alter_table("offers", schema=None) as batch_op:
        batch_op.drop_constraint("uq_offers_code", type_="unique")
        batch_op.drop_column("code")
