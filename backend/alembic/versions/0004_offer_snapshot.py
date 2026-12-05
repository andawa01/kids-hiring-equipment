"""snapshot the applied offer on bookings and booking items

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05 18:00:00.000000
"""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

COLUMNS = [
    ("bookings", "booking_offer_id", "fk_bookings_booking_offer", "ix_bookings_booking_offer_id"),
    ("booking_items", "offer_id", "fk_booking_items_offer", "ix_booking_items_offer_id"),
]


def upgrade() -> None:
    for table, column, fk, index in COLUMNS:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column(column, sa.Integer(), nullable=True))
            batch_op.create_foreign_key(fk, "offers", [column], ["id"], ondelete="SET NULL")
            batch_op.create_index(index, [column])


def downgrade() -> None:
    for table, column, fk, index in reversed(COLUMNS):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(index)
            batch_op.drop_constraint(fk, type_="foreignkey")
            batch_op.drop_column(column)
