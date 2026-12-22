"""Добавляет реквизиты проведения поступлений и автора движений."""

import sqlalchemy as sa
from alembic import op


revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("goods_receipts", "received_at", new_column_name="created_at")
    op.execute("ALTER INDEX ix_goods_receipts_received_at RENAME TO ix_goods_receipts_created_at")
    op.drop_constraint("ck_goods_receipts_status", "goods_receipts", type_="check")
    op.alter_column("goods_receipts", "status", existing_type=sa.String(6), type_=sa.String(9))
    op.create_check_constraint("ck_goods_receipts_status", "goods_receipts", "status IN ('draft', 'posted', 'cancelled')")
    op.add_column("goods_receipts", sa.Column("posted_at", sa.DateTime(timezone=True)))
    op.add_column("goods_receipts", sa.Column("posted_by", sa.Integer()))
    op.add_column("goods_receipts", sa.Column("comment", sa.Text()))
    op.create_foreign_key("fk_goods_receipts_posted_by", "goods_receipts", "users", ["posted_by"], ["id"], ondelete="RESTRICT")
    op.add_column("stock_movements", sa.Column("performed_by", sa.Integer()))
    op.create_foreign_key(
        "fk_stock_movements_performed_by", "stock_movements", "users", ["performed_by"], ["id"], ondelete="RESTRICT",
    )
    op.execute(
        "INSERT INTO warehouses (code, name) VALUES ('MAIN', 'Основной склад') "
        "ON CONFLICT (code) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_constraint("fk_stock_movements_performed_by", "stock_movements", type_="foreignkey")
    op.drop_column("stock_movements", "performed_by")
    op.drop_constraint("fk_goods_receipts_posted_by", "goods_receipts", type_="foreignkey")
    op.drop_column("goods_receipts", "comment")
    op.drop_column("goods_receipts", "posted_by")
    op.drop_column("goods_receipts", "posted_at")
    op.drop_constraint("ck_goods_receipts_status", "goods_receipts", type_="check")
    op.alter_column("goods_receipts", "status", existing_type=sa.String(9), type_=sa.String(6))
    op.create_check_constraint("ck_goods_receipts_status", "goods_receipts", "status IN ('draft', 'posted')")
    op.execute("ALTER INDEX ix_goods_receipts_created_at RENAME TO ix_goods_receipts_received_at")
    op.alter_column("goods_receipts", "created_at", new_column_name="received_at")
