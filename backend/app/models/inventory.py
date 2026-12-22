from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from .enums import MovementType, checked_enum

if TYPE_CHECKING:
    from .catalog import Product
    from .orders import SalesOrder
    from .receipts import GoodsReceipt


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)


class Stock(Base):
    __tablename__ = "stocks"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "product_id", name="uq_stocks_warehouse_product"),
        CheckConstraint("quantity_on_hand >= 0", name="ck_stocks_quantity_on_hand"),
        CheckConstraint("quantity_reserved >= 0", name="ck_stocks_quantity_reserved"),
        CheckConstraint("quantity_reserved <= quantity_on_hand", name="ck_stocks_reserved_within_on_hand"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"))
    quantity_on_hand: Mapped[int] = mapped_column(server_default="0")
    quantity_reserved: Mapped[int] = mapped_column(server_default="0")

    product: Mapped[Product] = relationship()
    warehouse: Mapped[Warehouse] = relationship()


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint(
            "quantity_delta <> 0 OR reserved_delta <> 0",
            name="ck_stock_movements_nonzero_change",
        ),
        CheckConstraint(
            "sales_order_id IS NULL OR goods_receipt_id IS NULL",
            name="ck_stock_movements_single_document",
        ),
        CheckConstraint(
            "movement_type NOT IN ('write_off', 'adjustment') OR length(btrim(coalesce(reason, ''))) > 0",
            name="ck_stock_movements_manual_reason",
        ),
        Index("ix_stock_movements_warehouse_created_at", "warehouse_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"))
    movement_type: Mapped[MovementType] = mapped_column(checked_enum(MovementType, "ck_stock_movements_type"))
    quantity_delta: Mapped[int] = mapped_column(server_default="0")
    reserved_delta: Mapped[int] = mapped_column(server_default="0")
    sales_order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id", ondelete="RESTRICT"), index=True)
    goods_receipt_id: Mapped[int | None] = mapped_column(
        ForeignKey("goods_receipts.id", ondelete="RESTRICT"), index=True
    )
    reason: Mapped[str | None] = mapped_column(Text)
    performed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_stock_movements_performed_by", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
    sales_order: Mapped[SalesOrder | None] = relationship()
    goods_receipt: Mapped[GoodsReceipt | None] = relationship()
