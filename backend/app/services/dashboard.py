from sqlalchemy import func, literal, select, true
from sqlalchemy.orm import Session

from ..models import Customer, Product, SalesOrder, StockMovement, Supplier
from ..models.enums import OrderStatus, UserRole
from ..permissions import ROLE_PERMISSIONS, Permission
from ..schemas.reports import DynamicsFilters
from . import inventory, orders, reports


def summary(db: Session, filters: DynamicsFilters, viewer: UserRole) -> dict:
    permissions = ROLE_PERMISSIONS[viewer]
    warehouse = inventory.resolve_warehouse(db, filters.warehouse_id)
    stocks = reports.stock_rows(warehouse.id).subquery()
    stock_totals = reports.stock_totals(stocks).subquery()
    statement = select(
        *[column for column in stock_totals.c if column.key != "row_count"],
        select(func.count()).select_from(Product).where(Product.is_active).scalar_subquery().label("active_products"),
    )
    for column, model, permission in (
        ("customers", Customer, Permission.CUSTOMERS_MANAGE),
        ("suppliers", Supplier, Permission.SUPPLIERS_READ),
    ):
        value = select(func.count()).select_from(model).scalar_subquery() if permission in permissions else literal(None)
        statement = statement.add_columns(value.label(column))

    sales_keys = ("order_count", "units", "amount", "average")
    can_read_sales = Permission.SALES_REPORTS_READ in permissions
    if can_read_sales:
        shipped = reports.shipped_orders(filters, warehouse_id=filters.warehouse_id)
        sales = reports.sales_totals(reports.order_facts(shipped)).subquery()
        statement = statement.select_from(stock_totals.join(sales, true())).add_columns(*(sales.c[key] for key in sales_keys))
    result = db.execute(statement).mappings().one()

    order_counts = reports.by_fields(
        select(SalesOrder.status, func.count()).group_by(SalesOrder.status),
        (SalesOrder.warehouse_id, filters.warehouse_id),
    )
    available_statuses = orders.WAREHOUSE_STATUSES if viewer == UserRole.WAREHOUSE_KEEPER else OrderStatus
    statuses = dict.fromkeys(available_statuses, 0)
    statuses.update(db.execute(orders.visible_orders(order_counts, viewer)).tuples().all())
    low = db.execute(
        select(stocks).where(stocks.c.state.in_(["empty", "low"])).order_by(
            stocks.c.quantity_available, stocks.c.product_id,
        ).limit(5)
    ).mappings().all()
    return {
        "active_products": result["active_products"],
        "stock": {key: result[key] for key in ("products", "on_hand", "reserved", "available", "low", "empty")},
        "low_stock": low,
        "customers": result["customers"],
        "suppliers": result["suppliers"],
        "orders_in_progress": sum(statuses[status] for status in (OrderStatus.CONFIRMED, OrderStatus.PICKING, OrderStatus.READY_TO_SHIP)),
        "orders_ready": statuses[OrderStatus.READY_TO_SHIP],
        "order_statuses": statuses,
        "sales": {key: result[key] for key in sales_keys} if can_read_sales else None,
    }


def recent_orders(db: Session, offset: int, limit: int, viewer: UserRole):
    show_amount = Permission.SALES_REPORTS_READ in ROLE_PERMISSIONS[viewer]
    amount = SalesOrder.total_amount if show_amount else literal(None)
    statement = select(
        SalesOrder.id, SalesOrder.order_number, Customer.company_name.label("customer"), SalesOrder.created_at,
        SalesOrder.status, amount.label("amount"),
    ).join(Customer, Customer.id == SalesOrder.customer_id)
    return db.execute(orders.visible_orders(statement, viewer).order_by(
        SalesOrder.created_at.desc(), SalesOrder.id.desc(),
    ).offset(offset).limit(limit)).mappings().all()


def recent_movements(db: Session, offset: int, limit: int):
    return db.execute(reports.movement_rows().order_by(
        StockMovement.created_at.desc(), StockMovement.id.desc(),
    ).offset(offset).limit(limit)).mappings().all()
