from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from .enums import ReceiptStatus, checked_enum

if TYPE_CHECKING:
    from .catalog import Product
    from .inventory import Warehouse
    from .partners import Supplier
    from .users import User


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_number: Mapped[str] = mapped_column(String(64), unique=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[ReceiptStatus] = mapped_column(
        checked_enum(ReceiptStatus, "ck_goods_receipts_status"), server_default=ReceiptStatus.DRAFT.value
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_goods_receipts_posted_by", ondelete="RESTRICT")
    )
    comment: Mapped[str | None] = mapped_column(Text)

    supplier: Mapped[Supplier] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    items: Mapped[list[GoodsReceiptItem]] = relationship(
        back_populates="receipt", passive_deletes="all", order_by="GoodsReceiptItem.id"
    )


class GoodsReceiptItem(Base):
    __tablename__ = "goods_receipt_items"
    __table_args__ = (
        UniqueConstraint("receipt_id", "product_id", name="uq_goods_receipt_items_receipt_product"),
        CheckConstraint("quantity > 0", name="ck_goods_receipt_items_quantity"),
        CheckConstraint("purchase_price >= 0", name="ck_goods_receipt_items_purchase_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("goods_receipts.id", ondelete="RESTRICT"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    quantity: Mapped[int]
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    receipt: Mapped[GoodsReceipt] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()
