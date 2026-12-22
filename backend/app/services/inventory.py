from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import Product, SalesOrder, Stock, StockMovement, Warehouse
from ..models.enums import MovementType
from ..schemas.warehouse import MovementFilters, StockFilters, StockRead
from .directory import DirectoryError, get_record


MAX_STOCK = 2147483647
MAIN_WAREHOUSE_CODE = "MAIN"


def resolve_warehouse(db: Session, warehouse_id: int | None) -> Warehouse:
    if warehouse_id is not None:
        return get_record(db, Warehouse, warehouse_id, "Склад не найден")
    warehouse = db.scalar(select(Warehouse).where(Warehouse.code == MAIN_WAREHOUSE_CODE))
    if warehouse is None:
        raise DirectoryError(404, "Основной склад MAIN не найден")
    return warehouse


def stock_quantities():
    on_hand = func.coalesce(Stock.quantity_on_hand, 0)
    reserved = func.coalesce(Stock.quantity_reserved, 0)
    return on_hand, reserved, on_hand - reserved


def stock_query(warehouse_id: int):
    on_hand, reserved, available = stock_quantities()
    statement = select(
        Product.id.label("product_id"),
        Product.sku,
        Product.name,
        Product.category_id,
        Product.min_stock,
        on_hand.label("quantity_on_hand"),
        reserved.label("quantity_reserved"),
        available.label("quantity_available"),
    ).outerjoin(Stock, and_(Stock.product_id == Product.id, Stock.warehouse_id == warehouse_id))
    return statement, on_hand, available


def has_low_stock(available):
    return available <= Product.min_stock


def list_stocks(db: Session, filters: StockFilters, *, only_low: bool = False) -> list[StockRead]:
    warehouse = resolve_warehouse(db, filters.warehouse_id)
    statement, on_hand, available = stock_query(warehouse.id)
    if filters.q:
        statement = statement.where(or_(
            Product.name.icontains(filters.q, autoescape=True),
            Product.sku.icontains(filters.q, autoescape=True),
        ))
    if filters.category_id is not None:
        statement = statement.where(Product.category_id == filters.category_id)
    if only_low or filters.low_stock is True:
        statement = statement.where(has_low_stock(available))
    elif filters.low_stock is False:
        statement = statement.where(~has_low_stock(available))
    if filters.out_of_stock is not None:
        statement = statement.where(available == 0 if filters.out_of_stock else available > 0)

    column = on_hand if filters.sort_by == "quantity_on_hand" else available
    ordering = column.asc() if filters.sort_order == "asc" else column.desc()
    rows = db.execute(statement.order_by(ordering, Product.id).offset(filters.offset).limit(filters.limit))
    return [StockRead(warehouse_id=warehouse.id, **row) for row in rows.mappings()]


def get_stock(db: Session, product_id: int, warehouse_id: int | None) -> StockRead:
    warehouse = resolve_warehouse(db, warehouse_id)
    statement, _, _ = stock_query(warehouse.id)
    row = db.execute(statement.where(Product.id == product_id)).mappings().one_or_none()
    if row is None:
        raise DirectoryError(404, "Товар не найден")
    return StockRead(warehouse_id=warehouse.id, **row)


def list_movements(db: Session, filters: MovementFilters) -> list[StockMovement]:
    statement = select(StockMovement)
    if filters.warehouse_id is not None:
        statement = statement.where(StockMovement.warehouse_id == filters.warehouse_id)
    if filters.product_id is not None:
        statement = statement.where(StockMovement.product_id == filters.product_id)
    if filters.movement_type is not None:
        statement = statement.where(StockMovement.movement_type == filters.movement_type)
    if filters.date_from is not None:
        statement = statement.where(StockMovement.created_at >= filters.date_from)
    if filters.date_to is not None:
        statement = statement.where(StockMovement.created_at < filters.date_to)
    if filters.sort_order == "asc":
        statement = statement.order_by(StockMovement.created_at.asc(), StockMovement.id.asc())
    else:
        statement = statement.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
    return list(db.scalars(statement.offset(filters.offset).limit(filters.limit)))


def _require_quantity(quantity: int) -> None:
    if type(quantity) is not int or not 1 <= quantity <= MAX_STOCK:
        raise DirectoryError(422, "Количество должно быть положительным целым числом")


def _lock_stock(db: Session, warehouse_id: int, product_id: int) -> Stock:
    get_record(db, Product, product_id, "Товар не найден")
    resolve_warehouse(db, warehouse_id)
    # Уникальная пара синхронизирует создание первой строки. FOR UPDATE
    # сериализует все следующие проверки и изменения этой же строки.
    db.execute(
        insert(Stock)
        .values(warehouse_id=warehouse_id, product_id=product_id)
        .on_conflict_do_nothing(constraint="uq_stocks_warehouse_product")
    )
    return db.scalars(
        select(Stock)
        .where(Stock.warehouse_id == warehouse_id, Stock.product_id == product_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()


def _record_change(
    db: Session,
    stock: Stock,
    movement_type: MovementType,
    actor_id: int,
    quantity_delta: int = 0,
    reserved_delta: int = 0,
    *,
    reason: str | None = None,
    receipt_id: int | None = None,
    order_id: int | None = None,
) -> StockMovement:
    on_hand = stock.quantity_on_hand + quantity_delta
    reserved = stock.quantity_reserved + reserved_delta
    if reserved < 0:
        raise DirectoryError(409, "Недостаточный резерв товара")
    if on_hand < reserved:
        raise DirectoryError(409, "Недостаточный доступный остаток товара")
    if on_hand > MAX_STOCK:
        raise DirectoryError(409, "Превышено максимальное складское количество")
    if quantity_delta == 0 and reserved_delta == 0:
        raise DirectoryError(409, "Остаток уже равен указанному количеству")

    stock.quantity_on_hand = on_hand
    stock.quantity_reserved = reserved
    movement = StockMovement(
        warehouse_id=stock.warehouse_id,
        product_id=stock.product_id,
        movement_type=movement_type,
        quantity_delta=quantity_delta,
        reserved_delta=reserved_delta,
        performed_by=actor_id,
        reason=reason,
        goods_receipt_id=receipt_id,
        sales_order_id=order_id,
        # Отмечаем момент записи после ожидания блокировки.
        created_at=func.clock_timestamp(),
    )
    db.add(movement)
    db.flush()
    return movement


def receive(
    db: Session, warehouse_id: int, product_id: int, quantity: int, receipt_id: int, actor_id: int,
    *, comment: str | None = None,
) -> StockMovement:
    _require_quantity(quantity)
    stock = _lock_stock(db, warehouse_id, product_id)
    return _record_change(
        db, stock, MovementType.RECEIPT, actor_id, quantity,
        receipt_id=receipt_id, reason=comment or "Проведение поступления",
    )


def write_off(db: Session, warehouse_id: int, product_id: int, quantity: int, reason: str, actor_id: int) -> StockMovement:
    _require_quantity(quantity)
    if not reason.strip():
        raise DirectoryError(422, "Укажите причину списания")
    stock = _lock_stock(db, warehouse_id, product_id)
    return _record_change(db, stock, MovementType.WRITE_OFF, actor_id, -quantity, reason=reason)


def adjust(
    db: Session, warehouse_id: int, product_id: int, quantity_on_hand: int, reason: str, actor_id: int
) -> StockMovement:
    if type(quantity_on_hand) is not int or not 0 <= quantity_on_hand <= MAX_STOCK:
        raise DirectoryError(422, "Фактический остаток должен быть неотрицательным целым числом")
    if not reason.strip():
        raise DirectoryError(422, "Укажите причину корректировки")
    stock = _lock_stock(db, warehouse_id, product_id)
    delta = quantity_on_hand - stock.quantity_on_hand
    return _record_change(db, stock, MovementType.ADJUSTMENT, actor_id, delta, reason=reason)


def order_reservations(db: Session, warehouse_id: int, order_id: int) -> dict[int, int]:
    """Возвращает положительный баланс по товарам под блокировкой заказа вызывающей стороны."""
    balance = func.sum(StockMovement.reserved_delta)
    return {
        product_id: quantity for product_id, quantity in db.execute(
            select(StockMovement.product_id, balance)
            .where(StockMovement.sales_order_id == order_id, StockMovement.warehouse_id == warehouse_id)
            .group_by(StockMovement.product_id)
            .having(balance > 0)
        )
    }


def _order_change(
    db: Session, warehouse_id: int, product_id: int, quantity: int, order_id: int, actor_id: int,
    kind: MovementType,
) -> StockMovement:
    _require_quantity(quantity)
    # Внутренние вызовы также соблюдают порядок: сначала заказ, затем остаток.
    order = db.scalar(select(SalesOrder).where(SalesOrder.id == order_id).with_for_update())
    if order is None:
        raise DirectoryError(404, "Заказ не найден")
    if order.warehouse_id != warehouse_id:
        raise DirectoryError(409, "Склад операции не совпадает со складом заказа")
    stock = _lock_stock(db, warehouse_id, product_id)
    if kind is not MovementType.RESERVE:
        # Баланс конкретного заказа читается под той же блокировкой, что и общий резерв.
        reserved_for_order = db.scalar(
            select(func.coalesce(func.sum(StockMovement.reserved_delta), 0)).where(
                StockMovement.sales_order_id == order_id,
                StockMovement.product_id == product_id,
                StockMovement.warehouse_id == warehouse_id,
            )
        )
        if reserved_for_order < quantity:
            raise DirectoryError(409, "Недостаточный резерв товара по заказу")
    return _record_change(
        db, stock, kind, actor_id,
        quantity_delta=-quantity if kind is MovementType.SHIPMENT else 0,
        reserved_delta=quantity if kind is MovementType.RESERVE else -quantity,
        order_id=order_id,
        reason="Складская операция по заказу",
    )


def reserve(db: Session, warehouse_id: int, product_id: int, quantity: int, order_id: int, actor_id: int) -> StockMovement:
    return _order_change(db, warehouse_id, product_id, quantity, order_id, actor_id, MovementType.RESERVE)


def release(db: Session, warehouse_id: int, product_id: int, quantity: int, order_id: int, actor_id: int) -> StockMovement:
    return _order_change(db, warehouse_id, product_id, quantity, order_id, actor_id, MovementType.RELEASE)


def ship(db: Session, warehouse_id: int, product_id: int, quantity: int, order_id: int, actor_id: int) -> StockMovement:
    return _order_change(db, warehouse_id, product_id, quantity, order_id, actor_id, MovementType.SHIPMENT)
