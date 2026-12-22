from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import GoodsReceipt, GoodsReceiptItem, Product, Supplier
from ..models.enums import ReceiptStatus
from ..schemas.receipts import ReceiptCreate, ReceiptFilters, ReceiptItemInput, ReceiptUpdate
from . import inventory
from .directory import DirectoryError, get_record


RECEIPT_DUPLICATE = "Поступление с таким номером уже существует"
RECEIPT_REFS_MISSING = "Поставщик, склад или товар больше не существует"


def list_receipts(db: Session, filters: ReceiptFilters) -> list[GoodsReceipt]:
    statement = select(GoodsReceipt).options(selectinload(GoodsReceipt.items))
    if filters.q:
        statement = statement.where(GoodsReceipt.receipt_number.icontains(filters.q, autoescape=True))
    if filters.supplier_id is not None:
        statement = statement.where(GoodsReceipt.supplier_id == filters.supplier_id)
    if filters.status is not None:
        statement = statement.where(GoodsReceipt.status == filters.status)
    if filters.date_from is not None:
        statement = statement.where(GoodsReceipt.created_at >= filters.date_from)
    if filters.date_to is not None:
        statement = statement.where(GoodsReceipt.created_at < filters.date_to)
    return list(db.scalars(
        statement.order_by(GoodsReceipt.created_at.desc(), GoodsReceipt.id.desc())
        .offset(filters.offset).limit(filters.limit)
    ))


def get_receipt(db: Session, identifier: int, *, lock: bool = False) -> GoodsReceipt:
    statement = select(GoodsReceipt).options(selectinload(GoodsReceipt.items)).where(GoodsReceipt.id == identifier)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    receipt = db.scalar(statement)
    if receipt is None:
        raise DirectoryError(404, "Поступление не найдено")
    return receipt


def _draft(db: Session, identifier: int) -> GoodsReceipt:
    receipt = get_receipt(db, identifier, lock=True)
    if receipt.status is not ReceiptStatus.DRAFT:
        raise DirectoryError(409, "Операция доступна только для черновика поступления")
    return receipt


def _check_products(db: Session, identifiers: set[int]) -> None:
    if identifiers:
        found = set(db.scalars(select(Product.id).where(Product.id.in_(identifiers))))
        if found != identifiers:
            raise DirectoryError(404, "Товар из позиции поступления не найден")


def _update_items(db: Session, receipt: GoodsReceipt, items: list[ReceiptItemInput]) -> None:
    intended = {item.product_id: item for item in items}
    _check_products(db, set(intended))
    for saved in receipt.items:
        desired = intended.pop(saved.product_id, None)
        if desired is None:
            db.delete(saved)
        else:
            saved.quantity = desired.quantity
            saved.purchase_price = desired.purchase_price
    receipt.items.extend(GoodsReceiptItem(**item.model_dump()) for item in intended.values())


def create_receipt(db: Session, data: ReceiptCreate, actor_id: int) -> GoodsReceipt:
    get_record(db, Supplier, data.supplier_id, "Поставщик не найден")
    warehouse = inventory.resolve_warehouse(db, data.warehouse_id)
    _check_products(db, {item.product_id for item in data.items})
    receipt = GoodsReceipt(
        receipt_number=data.receipt_number, supplier_id=data.supplier_id, warehouse_id=warehouse.id,
        status=ReceiptStatus.DRAFT, created_by=actor_id, comment=data.comment,
        items=[GoodsReceiptItem(**item.model_dump()) for item in data.items],
    )
    db.add(receipt)
    return receipt


def update_receipt(db: Session, identifier: int, data: ReceiptUpdate) -> GoodsReceipt:
    receipt = _draft(db, identifier)
    if data.supplier_id is not None:
        get_record(db, Supplier, data.supplier_id, "Поставщик не найден")
    if data.warehouse_id is not None:
        inventory.resolve_warehouse(db, data.warehouse_id)
    if data.items is not None:
        _update_items(db, receipt, data.items)
    for field, value in data.model_dump(exclude_unset=True, exclude={"items"}).items():
        setattr(receipt, field, value)
    return receipt


def cancel_receipt(db: Session, identifier: int) -> GoodsReceipt:
    receipt = _draft(db, identifier)
    receipt.status = ReceiptStatus.CANCELLED
    return receipt


def post_receipt(db: Session, identifier: int, actor_id: int) -> GoodsReceipt:
    receipt = _draft(db, identifier)
    if not receipt.items:
        raise DirectoryError(409, "Добавьте хотя бы одну позицию перед проведением")

    get_record(db, Supplier, receipt.supplier_id, "Поставщик не найден")
    inventory.resolve_warehouse(db, receipt.warehouse_id)
    _check_products(db, {item.product_id for item in receipt.items})
    for item in receipt.items:
        if item.quantity <= 0 or not item.purchase_price.is_finite() or item.purchase_price < 0:
            raise DirectoryError(422, "Некорректное количество или закупочная цена позиции")

    # Один порядок блокировок для документов, содержащих одни и те же товары.
    for item in sorted(receipt.items, key=lambda row: row.product_id):
        inventory.receive(
            db, receipt.warehouse_id, item.product_id, item.quantity, receipt.id, actor_id,
            comment=receipt.comment,
        )
    receipt.posted_at = datetime.now(UTC)
    receipt.posted_by = actor_id
    receipt.status = ReceiptStatus.POSTED
    return receipt
