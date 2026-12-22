import csv
import io
import re
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.engine import Engine

from ..models.enums import MovementType, OrderStatus
from ..schemas.reports import ReportType
from .reports import ReportQuery


SALES = (
    ("order_number", "Номер заказа"), ("customer", "Организация-клиент"), ("created_at", "Дата создания"),
    ("shipped_at", "Дата отгрузки"), ("units", "Единиц"), ("amount", "Стоимость заказа, руб."),
)
STOCKS = (
    ("sku", "Артикул"), ("name", "Товар"), ("category", "Категория"), ("quantity_on_hand", "Фактический остаток"),
    ("quantity_reserved", "Резерв"), ("quantity_available", "Доступно"), ("min_stock", "Минимум"), ("state", "Состояние"),
)
ANALYTICS = (("units", "Единиц"), ("order_count", "Отгруженных заказов"), ("amount", "Стоимость продаж, руб."))
COLUMNS = {
    ReportType.ORDERS: (*SALES[:3], ("status", "Статус"), *SALES[4:]),
    ReportType.SALES: SALES,
    ReportType.SHIPMENTS: (SALES[0], SALES[1], *SALES[3:], ("employee", "Сотрудник")),
    ReportType.STOCKS: STOCKS,
    ReportType.LOW_STOCK: STOCKS,
    ReportType.RECEIPTS: (
        ("receipt_number", "Номер документа"), ("supplier", "Поставщик"), ("posted_at", "Дата проведения"),
        ("positions", "Позиций"), ("units", "Единиц"), ("amount", "Закупочная стоимость, руб."),
    ),
    ReportType.MOVEMENTS: (
        ("created_at", "Дата и время"), ("product", "Товар"), ("sku", "Артикул"), ("movement_type", "Операция"),
        ("quantity_delta", "Изменение остатка"), ("reserved_delta", "Изменение резерва"),
        ("document", "Документ-основание"), ("employee", "Сотрудник"), ("reason", "Комментарий"),
    ),
    ReportType.TOP_PRODUCTS: (("sku", "Артикул"), ("name", "Товар"), ("category", "Категория"), *ANALYTICS),
    ReportType.CATEGORIES: (("name", "Категория"), *ANALYTICS),
    ReportType.CUSTOMERS: (("name", "Организация-клиент"), *ANALYTICS, ("average", "Средняя стоимость заказа, руб.")),
    ReportType.SALES_DYNAMICS: (("day", "Начало интервала"), *ANALYTICS),
}
MOVEMENTS = {
    MovementType.RECEIPT: "Поступление", MovementType.WRITE_OFF: "Списание",
    MovementType.ADJUSTMENT: "Корректировка", MovementType.RESERVE: "Резервирование",
    MovementType.RELEASE: "Освобождение резерва", MovementType.SHIPMENT: "Отгрузка",
}
STATES = {"empty": "Нет в наличии", "low": "Низкий остаток", "sufficient": "Достаточно"}
ORDER_STATUSES = {
    OrderStatus.DRAFT: "Черновик", OrderStatus.CONFIRMED: "Подтверждён", OrderStatus.PICKING: "Комплектуется",
    OrderStatus.READY_TO_SHIP: "Готов к отгрузке", OrderStatus.SHIPPED: "Отгружен", OrderStatus.CANCELLED: "Отменён",
}
FORMULA_START = re.compile(r"^[\s\u200b\u200c\u200d\ufeff]*[=+\-@＝＋－＠]")


def cell(key: str, value, zone: ZoneInfo):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone(zone).strftime("%d.%m.%Y %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    if isinstance(value, Decimal):
        return format(value, ".2f").replace(".", ",")
    if key == "movement_type":
        return MOVEMENTS[value]
    if key == "state":
        return STATES[value]
    if key == "status":
        return ORDER_STATUSES[value]
    if isinstance(value, str) and (FORMULA_START.match(value) or value.startswith(("\t", "\r", "\n"))):
        return "'" + value
    return value


def stream_csv(engine: Engine, report: ReportType, query: ReportQuery, zone: ZoneInfo) -> Iterator[bytes]:
    columns = COLUMNS[report]
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow([title for _, title in columns])
    yield buffer.getvalue().encode("utf-8-sig")
    statement = query.rows.limit(query.top) if query.top is not None else query.rows
    with engine.connect() as connection, connection.execute(statement.execution_options(yield_per=500)) as result:
        for batch in result.mappings().partitions(500):
            buffer.seek(0)
            buffer.truncate()
            writer.writerows([cell(key, row[key], zone) for key, _ in columns] for row in batch)
            yield buffer.getvalue().encode("utf-8")
