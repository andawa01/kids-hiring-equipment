"""track full and partial refunds on payments

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06 13:00:00.000000
"""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.add_column(sa.Column("refunded_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_check_constraint(
            "ck_payment_refund_bounds", "refunded_amount >= 0 AND refunded_amount <= amount"
        )


def downgrade() -> None:
    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.drop_constraint("ck_payment_refund_bounds", type_="check")
        batch_op.drop_column("refunded_at")
        batch_op.drop_column("refunded_amount")
