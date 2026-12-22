from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..models import Customer, OrderStatusHistory, Product, SalesOrder, SalesOrderItem
from ..models.enums import OrderStatus, UserRole
from ..schemas.orders import CustomerOrderFilters, OrderCreate, OrderFilters, OrderItemAdd, OrderUpdate
from . import inventory
from .directory import DirectoryError, get_record


WAREHOUSE_STATUSES = frozenset({OrderStatus.CONFIRMED, OrderStatus.PICKING, OrderStatus.READY_TO_SHIP})
TRANSITIONS = {
    OrderStatus.CONFIRMED: {OrderStatus.DRAFT},
    OrderStatus.PICKING: {OrderStatus.CONFIRMED},
    OrderStatus.READY_TO_SHIP: {OrderStatus.PICKING},
    OrderStatus.SHIPPED: {OrderStatus.READY_TO_SHIP},
    OrderStatus.CANCELLED: {OrderStatus.DRAFT, *WAREHOUSE_STATUSES},
}
DUPLICATE = "Номер заказа или товарная позиция уже существует"
MISSING_REFERENCE = "Клиент, склад или товар больше не существует"
MAX_TOTAL = Decimal("9999999999999999999999.99")


def visible_orders(statement, viewer: UserRole | None):
    if viewer == UserRole.WAREHOUSE_KEEPER:
        return statement.where(SalesOrder.status.in_(WAREHOUSE_STATUSES))
    return statement


def _order_page(statement, filters: CustomerOrderFilters):
    if isinstance(filters, OrderFilters):
        if filters.q:
            statement = statement.where(SalesOrder.order_number.icontains(filters.q, autoescape=True))
        if filters.customer_id is not None:
            statement = statement.where(SalesOrder.customer_id == filters.customer_id)
    if filters.status is not None:
        statement = statement.where(SalesOrder.status == filters.status)
    if filters.date_from is not None:
        statement = statement.where(SalesOrder.created_at >= filters.date_from)
    if filters.date_to is not None:
        statement = statement.where(SalesOrder.created_at < filters.date_to)
    sort = SalesOrder.created_at if filters.sort_by == "created_at" else SalesOrder.total_amount
    primary = sort.asc() if filters.sort_order == "asc" else sort.desc()
    return statement.order_by(primary, SalesOrder.id).offset(filters.offset).limit(filters.limit)


def list_orders(db: Session, filters: CustomerOrderFilters, *, customer_id: int) -> list[SalesOrder]:
    get_record(db, Customer, customer_id, "Клиент не найден")
    statement = select(SalesOrder).where(SalesOrder.customer_id == customer_id)
    return list(db.scalars(_order_page(statement, filters)))


def list_order_rows(db: Session, filters: OrderFilters, viewer: UserRole):
    item_count = select(func.count()).select_from(SalesOrderItem).where(
        SalesOrderItem.order_id == SalesOrder.id,
    ).scalar_subquery()
    statement = select(
        SalesOrder.__table__, Customer.company_name.label("customer_name"), item_count.label("item_count"),
    ).join(Customer, Customer.id == SalesOrder.customer_id)
    return db.execute(_order_page(visible_orders(statement, viewer), filters)).mappings().all()


def get_order(
    db: Session, identifier: int, *, lock: bool = False, viewer: UserRole | None = None
) -> SalesOrder:
    statement = select(SalesOrder).options(selectinload(SalesOrder.items)).where(SalesOrder.id == identifier)
    statement = visible_orders(statement, viewer)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    order = db.scalar(statement)
    if order is None:
        raise DirectoryError(404, "Заказ не найден")
    return order


def history(db: Session, identifier: int) -> list[OrderStatusHistory]:
    get_record(db, SalesOrder, identifier, "Заказ не найден")
    return list(db.scalars(
        select(OrderStatusHistory).where(OrderStatusHistory.order_id == identifier).order_by(OrderStatusHistory.id)
    ))


def _draft(db: Session, identifier: int) -> SalesOrder:
    order = get_order(db, identifier, lock=True)
    if order.status != OrderStatus.DRAFT:
        raise DirectoryError(409, "Изменять можно только черновик заказа")
    return order


def _allocate_number(db: Session, custom_number: str | None) -> tuple[int, str]:
    while True:
        identifier = db.execute(text("SELECT nextval(pg_get_serial_sequence('sales_orders', 'id'))")).scalar_one()
        if custom_number is not None:
            return identifier, custom_number
        number = f"ORD-{identifier:08d}"
        # Номер от последовательности уникален для новых заказов.
        # Пропускаем такое же значение, если его ранее ввели вручную.
        if db.scalar(select(SalesOrder.id).where(SalesOrder.order_number == number)) is None:
            return identifier, number


def _item_from_catalog(db: Session, data: OrderItemAdd) -> SalesOrderItem:
    product = get_record(db, Product, data.product_id, "Товар не найден")
    if not product.is_active:
        raise DirectoryError(409, "Товар из архива нельзя добавить в заказ")
    if not product.wholesale_price.is_finite() or product.wholesale_price < 0:
        raise DirectoryError(409, "У товара некорректная оптовая цена")
    return SalesOrderItem(product_id=product.id, quantity=data.quantity, unit_price=product.wholesale_price)


def _recalculate_total(db: Session, order: SalesOrder) -> None:
    try:
        db.flush()
    except IntegrityError as error:
        sqlstate = getattr(error.orig, "sqlstate", None)
        if sqlstate == "23503":
            raise DirectoryError(404, MISSING_REFERENCE) from error
        if sqlstate == "23505":
            raise DirectoryError(409, DUPLICATE) from error
        raise
    total = db.scalar(select(func.sum(SalesOrderItem.line_total)).where(SalesOrderItem.order_id == order.id))
    if total is not None and total > MAX_TOTAL:
        raise DirectoryError(422, "Общая стоимость заказа превышает допустимую сумму")
    order.total_amount = total if total is not None else Decimal("0.00")
    order.updated_at = func.clock_timestamp()


def create_order(
    db: Session, data: OrderCreate, actor_id: int, *, custom_number: str | None = None
) -> SalesOrder:
    get_record(db, Customer, data.customer_id, "Клиент не найден")
    warehouse = inventory.resolve_warehouse(db, data.warehouse_id)
    identifier, number = _allocate_number(db, custom_number)
    order = SalesOrder(
        id=identifier, order_number=number, customer_id=data.customer_id, warehouse_id=warehouse.id,
        created_by=actor_id, status=OrderStatus.DRAFT, comment=data.comment,
        items=[_item_from_catalog(db, item) for item in data.items],
    )
    db.add(order)
    _recalculate_total(db, order)
    return order


def update_order(db: Session, identifier: int, data: OrderUpdate) -> SalesOrder:
    order = _draft(db, identifier)
    if data.customer_id is not None:
        get_record(db, Customer, data.customer_id, "Клиент не найден")
    if data.warehouse_id is not None:
        inventory.resolve_warehouse(db, data.warehouse_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(order, field, value)
    order.updated_at = func.clock_timestamp()
    return order


def _find_item(order: SalesOrder, item_id: int) -> SalesOrderItem:
    for item in order.items:
        if item.id == item_id:
            return item
    raise DirectoryError(404, "Позиция заказа не найдена")


def add_item(db: Session, identifier: int, data: OrderItemAdd) -> SalesOrderItem:
    order = _draft(db, identifier)
    if any(item.product_id == data.product_id for item in order.items):
        raise DirectoryError(409, "Этот товар уже добавлен в заказ")
    item = _item_from_catalog(db, data)
    order.items.append(item)
    _recalculate_total(db, order)
    return item


def update_item(db: Session, identifier: int, item_id: int, quantity: int) -> SalesOrderItem:
    order = _draft(db, identifier)
    item = _find_item(order, item_id)
    item.quantity = quantity
    _recalculate_total(db, order)
    return item


def delete_item(db: Session, identifier: int, item_id: int) -> None:
    order = _draft(db, identifier)
    db.delete(_find_item(order, item_id))
    _recalculate_total(db, order)


def _validate_confirmation(db: Session, order: SalesOrder) -> None:
    if not order.items:
        raise DirectoryError(409, "Добавьте хотя бы одну позицию перед подтверждением")
    if any(item.quantity <= 0 for item in order.items):
        raise DirectoryError(422, "Количество товара должно быть положительным")
    get_record(db, Customer, order.customer_id, "Клиент не найден")
    inventory.resolve_warehouse(db, order.warehouse_id)
    ids = {item.product_id for item in order.items}
    # Читаем активность под блокировкой, чтобы исключить архивацию до завершения подтверждения.
    products = dict(db.execute(
        select(Product.id, Product.is_active).where(Product.id.in_(ids)).order_by(Product.id).with_for_update(read=True)
    ).all())
    if products.keys() != ids:
        raise DirectoryError(404, "Товар из позиции заказа не найден")
    if not all(products.values()):
        raise DirectoryError(409, "Заказ содержит товар из архива")


def transition_order(
    db: Session, identifier: int, target: OrderStatus, actor_id: int, *, reason: str | None = None
) -> SalesOrder:
    # Документ блокируется первым. Редактирование и остальные переходы используют ту же строку.
    order = get_order(db, identifier, lock=True)
    previous = order.status
    if previous not in TRANSITIONS.get(target, ()):
        raise DirectoryError(409, f"Переход из {previous.value} в {target.value} недоступен")

    operation = None
    if target == OrderStatus.CONFIRMED:
        _validate_confirmation(db, order)
        operation = inventory.reserve
    elif target == OrderStatus.SHIPPED:
        expected = {item.product_id: item.quantity for item in order.items}
        reservations = inventory.order_reservations(db, order.warehouse_id, order.id)
        if not expected or any(quantity > expected.get(product, 0) for product, quantity in reservations.items()):
            raise DirectoryError(409, "Резерв заказа не соответствует его составу")
        operation = inventory.ship
    elif target == OrderStatus.CANCELLED:
        if reason is None or not reason.strip():
            raise DirectoryError(422, "Укажите причину отмены заказа")
        if previous != OrderStatus.DRAFT:
            reservations = inventory.order_reservations(db, order.warehouse_id, order.id)
            for product_id, quantity in sorted(reservations.items()):
                inventory.release(db, order.warehouse_id, product_id, quantity, order.id, actor_id)

    if operation is not None:
        # Единый порядок блокировки остатков для заказов с пересекающимися позициями.
        for item in sorted(order.items, key=lambda row: row.product_id):
            operation(db, order.warehouse_id, item.product_id, item.quantity, order.id, actor_id)

    now = db.scalar(select(func.clock_timestamp()))
    order.status = target
    order.updated_at = now
    if target == OrderStatus.CONFIRMED:
        order.confirmed_at = now
    elif target == OrderStatus.SHIPPED:
        order.shipped_at = now
    db.add(OrderStatusHistory(
        order_id=order.id, previous_status=previous, new_status=target,
        changed_by=actor_id, changed_at=now, comment=reason,
    ))
    return order
