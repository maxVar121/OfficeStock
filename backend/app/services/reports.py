from dataclasses import dataclass
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Date, DateTime, Select, case, cast, distinct, func, literal, literal_column, or_, select
from sqlalchemy.orm import Session

from ..models import (
    Category, Customer, GoodsReceipt, GoodsReceiptItem, OrderStatusHistory, Product,
    SalesOrder, SalesOrderItem, StockMovement, Supplier, User,
)
from ..models.enums import MovementType, OrderStatus, ReceiptStatus
from ..schemas.reports import (
    AnalyticsFilters, CustomerAnalyticsFilters, DynamicsFilters, MovementReportFilters,
    OrderReportFilters, ProductAnalyticsFilters, ReceiptReportFilters, ReportPeriod, SalesFilters, StocksFilters,
)
from . import inventory


@dataclass(frozen=True)
class ReportQuery:
    rows: Select
    totals: Select
    top: int | None = None

    def page(self, db: Session, offset: int, limit: int) -> dict:
        totals = dict(db.execute(self.totals).mappings().one())
        total = totals.pop("row_count")
        if self.top is not None:
            total = min(total, self.top)
        page_size = min(limit, max(0, total - offset))
        items = db.execute(self.rows.offset(offset).limit(page_size)).mappings().all() if page_size else []
        return {"items": items, "total": total, "totals": totals or None}


def in_period(statement, column, filters: ReportPeriod):
    start, end = filters.bounds()
    if start is not None:
        statement = statement.where(column >= start)
    if end is not None:
        statement = statement.where(column < end)
    return statement


def by_fields(statement, *fields):
    return statement.where(*(column == value for column, value in fields if value is not None))


def ordered(statement, column, direction, key):
    order = column.asc() if direction == "asc" else column.desc()
    return statement.order_by(order.nulls_last(), key)


def row_count():
    return func.count().label("row_count")


def zero_sum(column):
    return func.coalesce(func.sum(column), 0)


def money(expression):
    return func.round(func.coalesce(expression, 0), 2)


def shipped_orders(filters: ReportPeriod, *, warehouse_id=None, customer_id=None, dated=False):
    orders = select(
        SalesOrder.id, SalesOrder.order_number, SalesOrder.customer_id, SalesOrder.created_at,
        SalesOrder.shipped_at, SalesOrder.total_amount.label("amount"),
    ).where(SalesOrder.status == OrderStatus.SHIPPED)
    if dated:
        orders = orders.where(SalesOrder.shipped_at.is_not(None))
    orders = by_fields(orders, (SalesOrder.warehouse_id, warehouse_id), (SalesOrder.customer_id, customer_id))
    return in_period(orders, SalesOrder.shipped_at, filters).cte("shipped_orders")


def order_quantities(orders):
    # Одна строка на заказ сохраняет сумму заказа при расчёте итогов.
    return select(
        SalesOrderItem.order_id, func.sum(SalesOrderItem.quantity).label("units"),
    ).join(orders, orders.c.id == SalesOrderItem.order_id).group_by(SalesOrderItem.order_id).subquery()


def order_facts(orders):
    quantities = order_quantities(orders)
    return select(
        *orders.c, func.coalesce(quantities.c.units, 0).label("units"),
    ).outerjoin(quantities, quantities.c.order_id == orders.c.id).subquery()


def sales_totals(facts):
    return select(
        row_count(), func.count().label("order_count"), zero_sum(facts.c.units).label("units"),
        money(func.sum(facts.c.amount)).label("amount"), money(func.avg(facts.c.amount)).label("average"),
    )


def sales(filters: SalesFilters, *, shipments=False) -> ReportQuery:
    facts = order_facts(shipped_orders(filters, warehouse_id=filters.warehouse_id, customer_id=filters.customer_id))
    rows = select(
        facts.c.id, facts.c.order_number, Customer.company_name.label("customer"), facts.c.created_at,
        facts.c.shipped_at, facts.c.units, facts.c.amount,
    ).join(Customer, Customer.id == facts.c.customer_id)
    if shipments:
        # История статусов фиксирует исполнителя для всего заказа, даже если в нём несколько позиций.
        employee = select(User.full_name).join(OrderStatusHistory, OrderStatusHistory.changed_by == User.id).where(
            OrderStatusHistory.order_id == facts.c.id, OrderStatusHistory.new_status == OrderStatus.SHIPPED,
        ).order_by(OrderStatusHistory.id.desc()).limit(1).correlate(facts).scalar_subquery()
        warehouse_employee = select(User.full_name).join(StockMovement, StockMovement.performed_by == User.id).where(
            StockMovement.sales_order_id == facts.c.id, StockMovement.movement_type == MovementType.SHIPMENT,
        ).order_by(StockMovement.id.desc()).limit(1).correlate(facts).scalar_subquery()
        rows = rows.add_columns(func.coalesce(employee, warehouse_employee).label("employee"))
    return ReportQuery(ordered(rows, rows.selected_columns[filters.sort_by], filters.sort_order, facts.c.id), sales_totals(facts))


def order_register(filters: OrderReportFilters) -> ReportQuery:
    matching = by_fields(
        select(SalesOrder.id, SalesOrder.order_number, SalesOrder.customer_id, SalesOrder.created_at,
               SalesOrder.status, SalesOrder.total_amount.label("amount")),
        (SalesOrder.status, filters.status), (SalesOrder.customer_id, filters.customer_id),
        (SalesOrder.warehouse_id, filters.warehouse_id),
    )
    if filters.q:
        matching = matching.where(SalesOrder.order_number.icontains(filters.q, autoescape=True))
    orders = in_period(matching, SalesOrder.created_at, filters).cte("matching_orders")
    facts = order_facts(orders)
    rows = select(
        facts.c.id, facts.c.order_number, Customer.company_name.label("customer"), facts.c.created_at,
        facts.c.status, facts.c.units, facts.c.amount,
    ).join(Customer, Customer.id == facts.c.customer_id)
    return ReportQuery(ordered(rows, rows.selected_columns[filters.sort_by], filters.sort_order, facts.c.id),
                       select(row_count()).select_from(orders))


def stock_rows(warehouse_id: int) -> Select:
    rows, _, available = inventory.stock_query(warehouse_id)
    state = case((available == 0, "empty"), (inventory.has_low_stock(available), "low"), else_="sufficient")
    return rows.join(Category, Category.id == Product.category_id).add_columns(
        literal(warehouse_id).label("warehouse_id"), Category.name.label("category"), state.label("state"),
    )


def stock_totals(rows):
    return select(
        row_count(), func.count().label("products"), zero_sum(rows.c.quantity_on_hand).label("on_hand"),
        zero_sum(rows.c.quantity_reserved).label("reserved"), zero_sum(rows.c.quantity_available).label("available"),
        func.count().filter(rows.c.state.in_(["empty", "low"])).label("low"),
        func.count().filter(rows.c.state == "empty").label("empty"),
    ).select_from(rows)


def stocks(db: Session, filters: StocksFilters, *, low_only=False) -> ReportQuery:
    warehouse = inventory.resolve_warehouse(db, filters.warehouse_id)
    rows = stock_rows(warehouse.id)
    if filters.q:
        rows = rows.where(or_(
            Product.name.icontains(filters.q, autoescape=True), Product.sku.icontains(filters.q, autoescape=True),
        ))
    if filters.category_id is not None:
        rows = rows.where(Product.category_id == filters.category_id)
    stock = rows.subquery()
    rows = select(stock)
    if low_only:
        rows = rows.where(stock.c.state.in_(["low", "empty"]))
    if filters.state is not None:
        rows = rows.where(stock.c.state == filters.state)
    if filters.out_of_stock is not None:
        rows = rows.where(stock.c.state == "empty" if filters.out_of_stock else stock.c.state != "empty")
    return ReportQuery(ordered(rows, stock.c[filters.sort_by], filters.sort_order, stock.c.product_id), stock_totals(rows.subquery()))


def receipts(filters: ReceiptReportFilters) -> ReportQuery:
    posted = select(
        GoodsReceipt.id, GoodsReceipt.receipt_number, GoodsReceipt.supplier_id, GoodsReceipt.posted_at,
    ).where(GoodsReceipt.status == ReceiptStatus.POSTED)
    posted = by_fields(posted, (GoodsReceipt.supplier_id, filters.supplier_id), (GoodsReceipt.warehouse_id, filters.warehouse_id))
    posted = in_period(posted, GoodsReceipt.posted_at, filters).cte("posted_receipts")
    lines = select(
        GoodsReceiptItem.receipt_id, func.count().label("positions"), func.sum(GoodsReceiptItem.quantity).label("units"),
        func.sum(GoodsReceiptItem.quantity * GoodsReceiptItem.purchase_price).label("amount"),
    ).join(posted, posted.c.id == GoodsReceiptItem.receipt_id).group_by(GoodsReceiptItem.receipt_id).subquery()
    facts = select(
        *posted.c, func.coalesce(lines.c.positions, 0).label("positions"), func.coalesce(lines.c.units, 0).label("units"),
        money(lines.c.amount).label("amount"),
    ).outerjoin(lines, lines.c.receipt_id == posted.c.id).subquery()
    rows = select(
        facts.c.id, facts.c.receipt_number, Supplier.name.label("supplier"), facts.c.posted_at,
        facts.c.positions, facts.c.units, facts.c.amount,
    ).join(Supplier, Supplier.id == facts.c.supplier_id)
    totals = select(
        row_count(), func.count().label("document_count"), zero_sum(facts.c.units).label("units"),
        money(func.sum(facts.c.amount)).label("amount"),
    )
    return ReportQuery(ordered(rows, rows.selected_columns[filters.sort_by], filters.sort_order, facts.c.id), totals)


def movement_rows() -> Select:
    return select(
        StockMovement.id, StockMovement.created_at, Product.name.label("product"), Product.sku,
        StockMovement.movement_type, StockMovement.quantity_delta, StockMovement.reserved_delta,
        func.coalesce(SalesOrder.order_number, GoodsReceipt.receipt_number).label("document"),
        User.full_name.label("employee"), StockMovement.reason,
    ).join(Product, Product.id == StockMovement.product_id).outerjoin(
        SalesOrder, SalesOrder.id == StockMovement.sales_order_id,
    ).outerjoin(GoodsReceipt, GoodsReceipt.id == StockMovement.goods_receipt_id).outerjoin(
        User, User.id == StockMovement.performed_by,
    )


def movements(filters: MovementReportFilters) -> ReportQuery:
    rows = by_fields(
        movement_rows(), (StockMovement.product_id, filters.product_id), (Product.category_id, filters.category_id),
        (StockMovement.warehouse_id, filters.warehouse_id), (StockMovement.movement_type, filters.movement_type),
    )
    rows = in_period(rows, StockMovement.created_at, filters)
    totals = select(row_count()).select_from(rows.with_only_columns(StockMovement.id).subquery())
    return ReportQuery(ordered(rows, rows.selected_columns[filters.sort_by], filters.sort_order, StockMovement.id), totals)


def item_analytics(filters: AnalyticsFilters, *, categories=False) -> ReportQuery:
    shipped = shipped_orders(filters, warehouse_id=filters.warehouse_id)
    grouping = Category if categories else Product
    rows = select(
        grouping.id, grouping.name,
        func.count(distinct(SalesOrderItem.order_id)).label("order_count"),
        func.sum(SalesOrderItem.quantity).label("units"), money(func.sum(SalesOrderItem.line_total)).label("amount"),
    ).select_from(SalesOrderItem).join(shipped, shipped.c.id == SalesOrderItem.order_id).join(
        Product, Product.id == SalesOrderItem.product_id,
    ).join(Category, Category.id == Product.category_id).group_by(grouping.id)
    top = None
    if isinstance(filters, ProductAnalyticsFilters):
        rows = rows.add_columns(Product.sku, Category.name.label("category")).group_by(Category.name)
        rows = by_fields(rows, (Product.category_id, filters.category_id))
        top = filters.top
    facts = rows.subquery()
    return ReportQuery(
        ordered(select(facts), facts.c[filters.sort_by], filters.sort_order, facts.c.id),
        select(row_count()).select_from(facts), top,
    )


def customers(filters: CustomerAnalyticsFilters) -> ReportQuery:
    shipped = shipped_orders(filters, warehouse_id=filters.warehouse_id, customer_id=filters.customer_id)
    facts = order_facts(shipped)
    totals = sales_totals(facts)
    rows = totals.with_only_columns(
        Customer.id, Customer.company_name.label("name"), *list(totals.selected_columns)[1:],
    ).select_from(facts).join(Customer, Customer.id == facts.c.customer_id).group_by(Customer.id).subquery()
    return ReportQuery(
        ordered(select(rows), rows.c[filters.sort_by], filters.sort_order, rows.c.id),
        select(row_count()).select_from(rows),
    )


def dynamics(db: Session, filters: DynamicsFilters):
    shipped = shipped_orders(filters, warehouse_id=filters.warehouse_id, dated=True)
    start, end = filters.bounds()
    if start is None or end is None:
        first, last = db.execute(select(func.min(shipped.c.shipped_at), func.max(shipped.c.shipped_at))).one()
        start, end = start or first, end or (last + timedelta(microseconds=1) if last else None)
    zone = ZoneInfo(filters.timezone)
    start_day = start.astimezone(zone).date() if start is not None else None
    last_day = (end - timedelta(microseconds=1)).astimezone(zone).date() if end is not None else None
    days = (last_day - start_day).days + 1 if start_day is not None and last_day is not None else 0
    bucket = "day" if days <= 45 else "week" if days <= 180 else "month"
    facts = order_facts(shipped)
    day = cast(func.date_trunc(bucket, func.timezone(filters.timezone, facts.c.shipped_at)), Date).label("day")
    totals = sales_totals(facts)
    amounts = select(day, totals.selected_columns.order_count, totals.selected_columns.units, totals.selected_columns.amount)
    amounts = amounts.group_by(day).subquery()
    # Календарный ряд сохраняет пустые интервалы между отгрузками. Пустая выборка возвращает пустой ряд.
    interval = {"day": "interval '1 day'", "week": "interval '1 week'", "month": "interval '1 month'"}[bucket]
    sequence = func.generate_series(
        func.date_trunc(bucket, cast(literal(start_day, Date), DateTime)),
        func.date_trunc(bucket, cast(literal(last_day, Date), DateTime)),
        literal_column(interval),
    )
    calendar = select(cast(sequence, Date).label("day")).where(select(shipped.c.id).exists()).cte("calendar")
    rows = select(
        calendar.c.day, func.coalesce(amounts.c.order_count, 0).label("order_count"),
        func.coalesce(amounts.c.units, 0).label("units"), money(amounts.c.amount).label("amount"),
    ).outerjoin(amounts, amounts.c.day == calendar.c.day).order_by(calendar.c.day)
    count_and_totals = totals.with_only_columns(
        select(func.count()).select_from(calendar).scalar_subquery().label("row_count"), *list(totals.selected_columns)[1:],
    )
    return ReportQuery(rows, count_and_totals), bucket
