from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Generic, Literal, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, BeforeValidator, Field, field_validator, model_validator

from ..models.enums import MovementType, OrderStatus
from .catalog import Identifier, ItemName, Page, SearchPage, Sku
from .warehouse import Period, StockRead


class ReportType(StrEnum):
    ORDERS = "orders"
    SALES = "sales"
    STOCKS = "stocks"
    LOW_STOCK = "low-stock"
    RECEIPTS = "receipts"
    SHIPMENTS = "shipments"
    MOVEMENTS = "movements"
    TOP_PRODUCTS = "top-products"
    CUSTOMERS = "customers"
    SALES_DYNAMICS = "sales-dynamics"
    CATEGORIES = "categories"


Direction = Literal["asc", "desc"]
StockState = Literal["sufficient", "low", "empty"]
Bucket = Literal["day", "week", "month"]
DEFAULT_TIMEZONE = "Europe/Moscow"
TopLimit = Annotated[Literal[5, 10], BeforeValidator(lambda value: int(value) if value in ("5", "10") else value)]


class ReportPeriod(Period):
    period: Literal["today", "week", "month", "year"] | None = None
    timezone: Annotated[str, Field(max_length=100)] = DEFAULT_TIMEZONE
    calendar_from: date | None = None
    calendar_to: date | None = None

    @field_validator("timezone")
    @classmethod
    def supported_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Укажите часовой пояс IANA") from None
        return value

    @model_validator(mode="after")
    def check_calendar(self):
        explicit = self.date_from is not None or self.date_to is not None
        calendar = self.calendar_from is not None or self.calendar_to is not None
        if sum((bool(self.period), explicit, calendar)) > 1:
            raise ValueError("Выберите один способ задания периода")
        if calendar:
            if self.calendar_from is None or self.calendar_to is None:
                raise ValueError("Укажите обе календарные даты")
            if self.calendar_from > self.calendar_to:
                raise ValueError("Дата окончания должна быть не раньше даты начала")
            if self.calendar_to == date.max:
                raise ValueError("Дата окончания выходит за пределы поддерживаемого диапазона")
        return self

    def bounds(self) -> tuple[datetime | None, datetime | None]:
        zone = ZoneInfo(self.timezone)
        if self.calendar_from is not None and self.calendar_to is not None:
            return (
                datetime.combine(self.calendar_from, time.min, zone),
                datetime.combine(self.calendar_to + timedelta(days=1), time.min, zone),
            )
        if self.period is None:
            return self.date_from, self.date_to
        today = datetime.now(zone).date()
        match self.period:
            case "today":
                start, end = today, today + timedelta(days=1)
            case "week":
                start = today - timedelta(days=today.weekday())
                end = start + timedelta(days=7)
            case "month":
                start = today.replace(day=1)
                end = (start + timedelta(days=32)).replace(day=1)
            case "year":
                start, end = date(today.year, 1, 1), date(today.year + 1, 1, 1)
        return datetime.combine(start, time.min, zone), datetime.combine(end, time.min, zone)


class SalesFilters(ReportPeriod):
    customer_id: Identifier | None = None
    warehouse_id: Identifier | None = None
    sort_by: Literal["shipped_at", "created_at", "amount", "units", "customer"] = "shipped_at"
    sort_order: Direction = "desc"


class OrderReportFilters(ReportPeriod):
    customer_id: Identifier | None = None
    warehouse_id: Identifier | None = None
    status: OrderStatus | None = None
    q: Sku | None = None
    sort_by: Literal["created_at", "order_number", "amount", "units", "status"] = "created_at"
    sort_order: Direction = "desc"


class StocksFilters(SearchPage):
    warehouse_id: Identifier | None = None
    category_id: Identifier | None = None
    out_of_stock: bool | None = None
    state: StockState | None = None
    sort_by: Literal["name", "sku", "quantity_available", "quantity_on_hand", "quantity_reserved", "min_stock"] = "quantity_available"
    sort_order: Direction = "asc"


class ReceiptReportFilters(ReportPeriod):
    supplier_id: Identifier | None = None
    warehouse_id: Identifier | None = None
    sort_by: Literal["posted_at", "supplier", "units", "amount"] = "posted_at"
    sort_order: Direction = "desc"


class MovementReportFilters(ReportPeriod):
    warehouse_id: Identifier | None = None
    product_id: Identifier | None = None
    category_id: Identifier | None = None
    movement_type: MovementType | None = None
    sort_by: Literal["created_at", "product", "quantity_delta", "reserved_delta"] = "created_at"
    sort_order: Direction = "desc"


class AnalyticsFilters(ReportPeriod):
    warehouse_id: Identifier | None = None
    sort_by: Literal["amount", "units", "order_count"] = "amount"
    sort_order: Direction = "desc"


class ProductAnalyticsFilters(AnalyticsFilters):
    category_id: Identifier | None = None
    sort_by: Literal["amount", "units"] = "units"
    top: TopLimit = 10


class CustomerAnalyticsFilters(AnalyticsFilters):
    customer_id: Identifier | None = None


class DynamicsFilters(ReportPeriod):
    warehouse_id: Identifier | None = None


class ExportFilters(ReportPeriod):
    warehouse_id: Identifier | None = None
    customer_id: Identifier | None = None
    supplier_id: Identifier | None = None
    category_id: Identifier | None = None
    product_id: Identifier | None = None
    movement_type: MovementType | None = None
    status: OrderStatus | None = None
    q: ItemName | None = None
    out_of_stock: bool | None = None
    state: StockState | None = None
    sort_by: Annotated[str, Field(max_length=30)] | None = None
    sort_order: Direction | None = None
    top: TopLimit | None = None


class RecentFilters(Page):
    limit: int = Field(default=5, ge=1, le=20)


class SalesTotals(BaseModel):
    order_count: int
    units: int
    amount: Decimal
    average: Decimal


class ReceiptTotals(BaseModel):
    document_count: int
    units: int
    amount: Decimal


class StockTotals(BaseModel):
    products: int
    on_hand: int
    reserved: int
    available: int
    low: int
    empty: int


class SalesRow(BaseModel):
    id: int
    order_number: str
    customer: str
    created_at: AwareDatetime
    shipped_at: AwareDatetime | None
    units: int
    amount: Decimal


class OrderReportRow(BaseModel):
    id: int
    order_number: str
    customer: str
    created_at: AwareDatetime
    status: OrderStatus
    units: int
    amount: Decimal


class ShipmentRow(SalesRow):
    employee: str | None


class StockRow(StockRead):
    category: str
    state: StockState


class ReceiptRow(BaseModel):
    id: int
    receipt_number: str
    supplier: str
    posted_at: AwareDatetime | None
    positions: int
    units: int
    amount: Decimal


class MovementRow(BaseModel):
    id: int
    created_at: AwareDatetime
    product: str
    sku: str
    movement_type: MovementType
    quantity_delta: int
    reserved_delta: int
    document: str | None
    employee: str | None
    reason: str | None


class AnalyticsRow(BaseModel):
    id: int
    name: str
    order_count: int
    units: int
    amount: Decimal


class ProductAnalyticsRow(AnalyticsRow):
    sku: str
    category: str


class CustomerAnalyticsRow(AnalyticsRow):
    average: Decimal


class DynamicsRow(BaseModel):
    day: date
    order_count: int
    units: int
    amount: Decimal


Row = TypeVar("Row", bound=BaseModel)
Totals = TypeVar("Totals", bound=BaseModel)


class ReportPage(BaseModel, Generic[Row, Totals]):
    items: list[Row]
    total: int
    totals: Totals | None = None


class DynamicsPage(ReportPage[DynamicsRow, SalesTotals]):
    bucket: Bucket


class RecentOrder(BaseModel):
    id: int
    order_number: str
    customer: str
    created_at: AwareDatetime
    status: OrderStatus
    amount: Decimal | None


class DashboardSummary(BaseModel):
    active_products: int
    stock: StockTotals
    low_stock: list[StockRow]
    customers: int | None
    suppliers: int | None
    orders_in_progress: int
    orders_ready: int
    order_statuses: dict[OrderStatus, int]
    sales: SalesTotals | None


class ReportOption(BaseModel):
    id: int
    name: str
