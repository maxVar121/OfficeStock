"""Добавляет даты заказа и журнал переходов между статусами."""

import sqlalchemy as sa
from alembic import op


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

ORDER_STATUSES = ("draft", "confirmed", "picking", "ready_to_ship", "shipped", "cancelled")


def upgrade() -> None:
    op.add_column("sales_orders", sa.Column("updated_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE sales_orders SET updated_at = created_at")
    op.alter_column("sales_orders", "updated_at", nullable=False, server_default=sa.func.now())
    op.add_column("sales_orders", sa.Column("confirmed_at", sa.DateTime(timezone=True)))
    op.add_column("sales_orders", sa.Column("shipped_at", sa.DateTime(timezone=True)))
    op.create_table(
        "order_status_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("sales_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("previous_status", sa.Enum(
            *ORDER_STATUSES, name="ck_order_history_previous", native_enum=False, create_constraint=True
        ), nullable=False),
        sa.Column("new_status", sa.Enum(
            *ORDER_STATUSES, name="ck_order_history_new", native_enum=False, create_constraint=True
        ), nullable=False),
        sa.Column("changed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("comment", sa.Text()),
    )
    op.create_index("ix_order_history_order_id_id", "order_status_history", ["order_id", "id"])


def downgrade() -> None:
    op.drop_table("order_status_history")
    op.drop_column("sales_orders", "shipped_at")
    op.drop_column("sales_orders", "confirmed_at")
    op.drop_column("sales_orders", "updated_at")
