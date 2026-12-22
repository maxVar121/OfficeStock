from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from ..dependencies import Database, get_current_user, require_permission
from ..models import Customer, SalesOrder, User, Warehouse
from ..models.enums import OrderStatus, UserRole
from ..permissions import Permission
from ..schemas.catalog import Page
from ..schemas.reports import (
    AnalyticsFilters, AnalyticsRow, CustomerAnalyticsFilters, CustomerAnalyticsRow, DashboardSummary,
    DynamicsFilters, DynamicsPage, ExportFilters, MovementReportFilters, MovementRow, OrderReportFilters, OrderReportRow, ProductAnalyticsFilters,
    ProductAnalyticsRow, ReceiptReportFilters, ReceiptRow, ReceiptTotals, RecentFilters, RecentOrder, ReportOption,
    ReportPage, ReportType, SalesFilters, SalesRow, SalesTotals, ShipmentRow, StocksFilters, StockRow, StockTotals,
)
from ..services import dashboard, reports
from ..services.report_csv import stream_csv


router = APIRouter(prefix="/reports", tags=["Отчёты"])
dashboard_router = APIRouter(prefix="/dashboard", tags=["Главная панель"])
CurrentUser = Annotated[User, Depends(get_current_user)]

REPORT_PERMISSIONS = {
    ReportType.ORDERS: Permission.SALES_REPORTS_READ,
    ReportType.SALES: Permission.SALES_REPORTS_READ,
    ReportType.STOCKS: Permission.STOCK_READ,
    ReportType.LOW_STOCK: Permission.STOCK_REPORTS_READ,
    ReportType.RECEIPTS: Permission.RECEIPTS_MANAGE,
    ReportType.SHIPMENTS: Permission.ORDERS_FULFILL,
    ReportType.MOVEMENTS: Permission.STOCK_HISTORY_READ,
    ReportType.TOP_PRODUCTS: Permission.SALES_REPORTS_READ,
    ReportType.CUSTOMERS: Permission.SALES_REPORTS_READ,
    ReportType.SALES_DYNAMICS: Permission.SALES_REPORTS_READ,
    ReportType.CATEGORIES: Permission.SALES_REPORTS_READ,
}


def can_read(report: ReportType):
    return Depends(require_permission(REPORT_PERMISSIONS[report]))


@dashboard_router.get("/summary", response_model=DashboardSummary, dependencies=[Depends(require_permission(Permission.STOCK_READ))])
def summary(db: Database, filters: Annotated[DynamicsFilters, Query()], user: CurrentUser):
    return dashboard.summary(db, filters, user.role)


@dashboard_router.get("/recent-orders", response_model=list[RecentOrder], dependencies=[Depends(require_permission(Permission.ORDERS_READ))])
def recent_orders(db: Database, filters: Annotated[RecentFilters, Query()], user: CurrentUser):
    return dashboard.recent_orders(db, filters.offset, filters.limit, user.role)


@dashboard_router.get("/recent-movements", response_model=list[MovementRow], dependencies=[can_read(ReportType.MOVEMENTS)])
def recent_movements(db: Database, filters: Annotated[RecentFilters, Query()]):
    return dashboard.recent_movements(db, filters.offset, filters.limit)


@router.get("/warehouses", response_model=list[ReportOption], dependencies=[can_read(ReportType.STOCKS)])
def warehouses(db: Database, filters: Annotated[Page, Query()]):
    return db.execute(select(Warehouse.id, Warehouse.name).order_by(
        Warehouse.name, Warehouse.id,
    ).offset(filters.offset).limit(filters.limit)).mappings().all()


@router.get("/customer-options", response_model=list[ReportOption], dependencies=[Depends(require_permission(Permission.ORDERS_READ))])
def customer_options(db: Database, filters: Annotated[Page, Query()], user: CurrentUser):
    statement = select(Customer.id, Customer.company_name.label("name"))
    if user.role == UserRole.WAREHOUSE_KEEPER:
        statement = statement.where(select(SalesOrder.id).where(
            SalesOrder.customer_id == Customer.id, SalesOrder.status == OrderStatus.SHIPPED,
        ).exists())
    return db.execute(statement.order_by(
        Customer.company_name, Customer.id,
    ).offset(filters.offset).limit(filters.limit)).mappings().all()


@router.get("/sales", response_model=ReportPage[SalesRow, SalesTotals], dependencies=[can_read(ReportType.SALES)])
def sales(db: Database, filters: Annotated[SalesFilters, Query()]):
    return reports.sales(filters).page(db, filters.offset, filters.limit)


@router.get("/orders", response_model=ReportPage[OrderReportRow, BaseModel], dependencies=[can_read(ReportType.ORDERS)])
def order_register(db: Database, filters: Annotated[OrderReportFilters, Query()]):
    return reports.order_register(filters).page(db, filters.offset, filters.limit)


@router.get("/shipments", response_model=ReportPage[ShipmentRow, SalesTotals], dependencies=[can_read(ReportType.SHIPMENTS)])
def shipments(db: Database, filters: Annotated[SalesFilters, Query()]):
    return reports.sales(filters, shipments=True).page(db, filters.offset, filters.limit)


@router.get("/stocks", response_model=ReportPage[StockRow, StockTotals], dependencies=[can_read(ReportType.STOCKS)])
def stocks(db: Database, filters: Annotated[StocksFilters, Query()]):
    return reports.stocks(db, filters).page(db, filters.offset, filters.limit)


@router.get("/low-stock", response_model=ReportPage[StockRow, StockTotals], dependencies=[can_read(ReportType.LOW_STOCK)])
def low_stock(db: Database, filters: Annotated[StocksFilters, Query()]):
    return reports.stocks(db, filters, low_only=True).page(db, filters.offset, filters.limit)


@router.get("/receipts", response_model=ReportPage[ReceiptRow, ReceiptTotals], dependencies=[can_read(ReportType.RECEIPTS)])
def receipts(db: Database, filters: Annotated[ReceiptReportFilters, Query()]):
    return reports.receipts(filters).page(db, filters.offset, filters.limit)


@router.get("/movements", response_model=ReportPage[MovementRow, BaseModel], dependencies=[can_read(ReportType.MOVEMENTS)])
def movements(db: Database, filters: Annotated[MovementReportFilters, Query()]):
    return reports.movements(filters).page(db, filters.offset, filters.limit)


@router.get("/top-products", response_model=ReportPage[ProductAnalyticsRow, BaseModel], dependencies=[can_read(ReportType.TOP_PRODUCTS)])
def top_products(db: Database, filters: Annotated[ProductAnalyticsFilters, Query()]):
    return reports.item_analytics(filters).page(db, filters.offset, filters.limit)


@router.get("/categories", response_model=ReportPage[AnalyticsRow, BaseModel], dependencies=[can_read(ReportType.CATEGORIES)])
def categories(db: Database, filters: Annotated[AnalyticsFilters, Query()]):
    return reports.item_analytics(filters, categories=True).page(db, filters.offset, filters.limit)


@router.get("/customers", response_model=ReportPage[CustomerAnalyticsRow, BaseModel], dependencies=[can_read(ReportType.CUSTOMERS)])
def customers(db: Database, filters: Annotated[CustomerAnalyticsFilters, Query()]):
    return reports.customers(filters).page(db, filters.offset, filters.limit)


@router.get("/sales-dynamics", response_model=DynamicsPage, dependencies=[can_read(ReportType.SALES_DYNAMICS)])
def sales_dynamics(db: Database, filters: Annotated[DynamicsFilters, Query()]):
    query, bucket = reports.dynamics(db, filters)
    return {**query.page(db, filters.offset, filters.limit), "bucket": bucket}


FILTER_MODELS = {
    ReportType.ORDERS: OrderReportFilters,
    ReportType.SALES: SalesFilters,
    ReportType.SHIPMENTS: SalesFilters,
    ReportType.STOCKS: StocksFilters,
    ReportType.LOW_STOCK: StocksFilters,
    ReportType.RECEIPTS: ReceiptReportFilters,
    ReportType.MOVEMENTS: MovementReportFilters,
    ReportType.TOP_PRODUCTS: ProductAnalyticsFilters,
    ReportType.CATEGORIES: AnalyticsFilters,
    ReportType.CUSTOMERS: CustomerAnalyticsFilters,
    ReportType.SALES_DYNAMICS: DynamicsFilters,
}


def export_query(db, report, options):
    model = FILTER_MODELS[report]
    fields = options.model_dump(exclude_defaults=True, exclude={"offset", "limit"})
    if model is StocksFilters:
        fields.pop("timezone", None)
    try:
        filters = model.model_validate(fields)
    except ValidationError as error:
        raise RequestValidationError([{**item, "loc": ("query", *item["loc"])} for item in error.errors()]) from error
    match report:
        case ReportType.ORDERS:
            return reports.order_register(filters)
        case ReportType.SALES | ReportType.SHIPMENTS:
            return reports.sales(filters, shipments=report == ReportType.SHIPMENTS)
        case ReportType.STOCKS | ReportType.LOW_STOCK:
            return reports.stocks(db, filters, low_only=report == ReportType.LOW_STOCK)
        case ReportType.RECEIPTS:
            return reports.receipts(filters)
        case ReportType.MOVEMENTS:
            return reports.movements(filters)
        case ReportType.TOP_PRODUCTS | ReportType.CATEGORIES:
            return reports.item_analytics(filters, categories=report == ReportType.CATEGORIES)
        case ReportType.CUSTOMERS:
            return reports.customers(filters)
        case ReportType.SALES_DYNAMICS:
            return reports.dynamics(db, filters)[0]


@router.get(
    "/{report_type}/export", response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "CSV в UTF-8 с BOM"}},
)
def export(report_type: ReportType, db: Database, filters: Annotated[ExportFilters, Query()], user: CurrentUser):
    require_permission(REPORT_PERMISSIONS[report_type])(user)
    query = export_query(db, report_type, filters)
    zone = ZoneInfo(filters.timezone)
    filename = f"{report_type.value.replace('-', '_')}_report_{datetime.now(zone).date()}.csv"
    engine = db.get_bind()
    # Поток владеет своим курсором. Соединение проверки прав возвращаем в пул до отправки файла.
    db.close()
    return StreamingResponse(
        stream_csv(engine, report_type, query, zone),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
