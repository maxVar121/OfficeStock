import csv
import io
import os
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from backend.app.models import Customer, GoodsReceipt, Product, SalesOrder, StockMovement, Warehouse
from test_auth import api
from test_catalog import separate_database
from test_orders import act, create_order, customers, user_request
from test_warehouse import item, post, receipt, scenario


pytestmark = pytest.mark.skipif(
    os.getenv("OFFICESTOCK_TEST_POSTGRES") != "1", reason="Для отчётов нужен PostgreSQL"
)
PERIOD = {"date_from": "2026-03-01T00:00:00+03:00", "date_to": "2026-03-02T00:00:00+03:00"}


@pytest.fixture
def reports(scenario, customers):
    request, _, _, (table, chair), (_, _, engine, schema) = scenario
    delivery = receipt(scenario, "ПСТ-1", item(table, 20, "5.25"), item(chair, 5, "12.35"))
    assert post(scenario, delivery).status_code == 200
    receipt(scenario, "Черновик", item(table, 10))
    cancelled = receipt(scenario, "Отмена", item(chair, 10))
    assert request("POST", f"/receipts/{cancelled['id']}/cancel").status_code == 200
    orders = [
        create_order(scenario, customers[0], (table, 2), (chair, 2)),
        create_order(scenario, customers[1], (table, 2)),
        create_order(scenario, customers[1], (table, 9)),
    ]
    for order in orders:
        for action in ("confirm", "start-picking", "complete-picking", "ship"):
            result = act(scenario, order, action)
            assert result.status_code == 200, result.text
    draft = create_order(scenario, customers[0], (chair, 2))
    cancelled_order = create_order(scenario, customers[0], (table, 2))
    assert act(scenario, cancelled_order, "cancel", json={"reason": "Отмена"}).status_code == 200
    ready = create_order(scenario, customers[0], (table, 3), (chair, 3))
    for action in ("confirm", "start-picking", "complete-picking"):
        assert act(scenario, ready, action).status_code == 200
    ids = [order["id"] for order in orders]
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        db.execute(update(SalesOrder).values(created_at=datetime.fromisoformat("2026-02-28T00:00:00+03:00")))
        for order_id, when in zip(ids, ("01T00:00:00", "01T23:59:59", "02T00:00:00"), strict=True):
            db.execute(update(SalesOrder).where(SalesOrder.id == order_id).values(
                shipped_at=datetime.fromisoformat(f"2026-03-{when}+03:00")
            ))
        db.execute(update(Product).where(Product.id == table).values(wholesale_price=999))
        db.execute(update(Customer).where(Customer.id == customers[0]).values(company_name='  =СУММ(1;2) "Мебель"'))
        stamp = datetime.fromisoformat(PERIOD["date_from"])
        db.execute(update(GoodsReceipt).where(GoodsReceipt.id == delivery["id"]).values(posted_at=stamp))
        db.execute(update(StockMovement).values(created_at=stamp))
    return scenario, customers, ids, draft["id"]


def get_report(scenario, name, **params):
    response = scenario[0]("GET", f"/reports/{name}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_sales_sum_average_filters_and_empty(reports):
    scenario, customers, ids, draft_id = reports
    sales = get_report(scenario, "sales", **PERIOD, sort_by="shipped_at", sort_order="asc", limit=1)
    assert [row["id"] for row in sales["items"]] == ids[:1]
    assert sales["total"] == 2
    assert sales["totals"] == {"order_count": 2, "units": 6, "amount": "80.00", "average": "40.00"}
    assert sales["items"][0]["units"] == 4
    customer = get_report(scenario, "sales", **PERIOD, customer_id=customers[1], warehouse_id=scenario[1])
    assert [row["id"] for row in customer["items"]] == ids[1:2]
    all_orders = get_report(scenario, "sales")
    assert all_orders["total"] == 3 and draft_id not in {row["id"] for row in all_orders["items"]}
    empty = get_report(scenario, "sales", customer_id=2147483647)
    assert empty == {"items": [], "total": 0, "totals": {"order_count": 0, "units": 0, "amount": "0.00", "average": "0.00"}}
    request = scenario[0]
    assert request("GET", "/reports/sales", params={"date_from": PERIOD["date_to"], "date_to": PERIOD["date_from"]}).status_code == 422
    assert request("GET", "/reports/sales", params={"timezone": "bogus"}).status_code == 422
    assert request("GET", "/reports/sales", params={"period": "today", **PERIOD}).status_code == 422


def test_order_register_filters_creation_date_and_exports_drafts(reports):
    scenario, customers, _, draft_id = reports
    manager = user_request(scenario, "manager-test")
    request = scenario[0]
    filters = {"calendar_from": "2026-02-28", "calendar_to": "2026-02-28", "status": "draft", "customer_id": customers[0]}
    response = manager("GET", "/reports/orders", params=filters)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    row, = response.json()["items"]
    assert (row["id"], row["status"], row["units"], row["amount"]) == (draft_id, "draft", 2, "40.00")
    excluded = manager("GET", "/reports/orders", params={**filters, "calendar_from": "2026-03-01", "calendar_to": "2026-03-01"})
    assert excluded.json()["items"] == []
    csv_report = manager("GET", "/reports/orders/export", params={**filters, "offset": 5})
    assert csv_report.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_report.content.decode("utf-8-sig")), delimiter=";"))
    assert len(rows) == 2 and "Черновик" in rows[1] and row["order_number"] in rows[1]
    keeper = user_request(scenario, "worker-test")
    for path in ("/reports/orders", "/reports/orders/export"):
        assert keeper("GET", path).status_code == 403
        assert request("GET", path).status_code == 200


def test_dashboard_and_stock(reports):
    scenario, _, _, _ = reports
    request = scenario[0]
    response = request("GET", "/dashboard/summary", params=PERIOD)
    assert response.status_code == 200, response.text
    dashboard = response.json()
    assert dashboard["active_products"] == dashboard["customers"] == 2
    assert dashboard["suppliers"] == 1
    assert dashboard["orders_in_progress"] == dashboard["orders_ready"] == 1
    assert dashboard["stock"] == {"products": 2, "on_hand": 10, "reserved": 6, "available": 4, "low": 1, "empty": 1}
    assert dashboard["sales"]["amount"] == "80.00"
    assert dashboard["order_statuses"]["shipped"] == 3
    assert request("GET", "/dashboard/recent-orders", params={"limit": 1}).json()[0]["order_number"]
    assert request("GET", "/dashboard/recent-movements", params={"limit": 1}).json()[0]["sku"]
    stocks = get_report(scenario, "stocks", q="стол", warehouse_id=scenario[1], out_of_stock=False)
    assert stocks["total"] == 1 and stocks["items"][0]["quantity_available"] == 4
    low = get_report(scenario, "low-stock", state="empty")["items"]
    assert [row["sku"] for row in low] == ["CHAIR-01"]
    assert get_report(scenario, "stocks", state="sufficient", category_id=low[0]["category_id"])["total"] == 1


def test_receipts_shipments_and_movement_reports(reports):
    scenario, customers, ids, _ = reports
    receipts = get_report(scenario, "receipts", **PERIOD, supplier_id=scenario[2])
    assert receipts["totals"] == {"document_count": 1, "units": 25, "amount": "166.75"}
    assert receipts["items"][0]["positions"] == 2
    assert get_report(scenario, "receipts")["total"] == 1
    shipments = get_report(scenario, "shipments", **PERIOD, customer_id=customers[0])
    assert shipments["items"][0]["id"] == ids[0] and shipments["items"][0]["employee"]
    category_id = get_report(scenario, "stocks")["items"][0]["category_id"]
    movements = get_report(scenario, "movements", **PERIOD, product_id=scenario[3][0], category_id=category_id, movement_type="receipt")
    row, = movements["items"]
    assert (row["sku"], row["quantity_delta"], row["document"], row["reason"]) == ("TABLE-01", 20, "ПСТ-1", "Проверка")
    assert row["employee"]


def test_analytics_and_timezone_buckets(reports):
    scenario, _, _, _ = reports
    products = get_report(scenario, "top-products", **PERIOD, sort_by="amount", top=5)["items"]
    assert [(row["sku"], row["units"], row["order_count"], Decimal(row["amount"])) for row in products] == [
        ("TABLE-01", 4, 2, Decimal(40)), ("CHAIR-01", 2, 1, Decimal(40)),
    ]
    clients = get_report(scenario, "customers", **PERIOD)["items"]
    assert [row["amount"] for row in clients] == ["60.00", "20.00"]
    assert [row["average"] for row in clients] == ["60.00", "20.00"]
    category, = get_report(scenario, "categories", **PERIOD)["items"]
    assert category["units"] == 6 and category["order_count"] == 2 and category["amount"] == "80.00"
    dynamics = get_report(scenario, "sales-dynamics", **PERIOD, timezone="Europe/Moscow")
    assert dynamics["bucket"] == "day" and dynamics["items"] == [
        {"day": "2026-03-01", "order_count": 2, "units": 6, "amount": "80.00"}
    ]
    assert get_report(scenario, "sales-dynamics", period="year")["bucket"] == "month"


def test_calendar_dates_utc_and_empty_buckets(reports):
    scenario, _, _, _ = reports
    bounds = {"calendar_from": "2026-03-01", "calendar_to": "2026-03-03"}
    local = get_report(scenario, "sales", **{**bounds, "calendar_to": "2026-03-01"}, timezone="Europe/Moscow")
    utc = get_report(scenario, "sales", **{**bounds, "calendar_to": "2026-03-01"}, timezone="UTC")
    assert local["total"] == 2 and utc["total"] == 2
    assert local["totals"]["amount"] == "80.00" and utc["totals"]["amount"] == "110.00"
    dynamics = get_report(scenario, "sales-dynamics", **bounds, timezone="Europe/Moscow")
    assert dynamics["total"] == 3 and dynamics["items"][-1] == {
        "day": "2026-03-03", "order_count": 0, "units": 0, "amount": "0.00",
    }
    response = scenario[0]("GET", "/reports/sales", params={**bounds, "calendar_to": "2026-02-28"})
    assert response.status_code == 422


def test_report_legacy_documents_without_dates(reports):
    scenario, _, ids, _ = reports
    _, _, _, _, (_, _, engine, schema) = scenario
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        db.execute(update(SalesOrder).where(SalesOrder.id == ids[2]).values(shipped_at=None))
        db.execute(update(GoodsReceipt).values(posted_at=None))
        other = Warehouse(code="SECOND", name="Другой склад")
        db.add(other)
        db.flush()
        other_id = other.id
    assert get_report(scenario, "sales")["items"][-1]["shipped_at"] is None
    assert get_report(scenario, "sales-dynamics")["totals"]["order_count"] == 2
    assert get_report(scenario, "receipts")["items"][0]["posted_at"] is None
    assert get_report(scenario, "receipts", **PERIOD)["total"] == 0
    assert get_report(scenario, "stocks", warehouse_id=other_id)["totals"]["on_hand"] == 0


def test_dashboard_uses_existing_warehouse_order_visibility(reports):
    scenario, _, _, _ = reports
    request = user_request(scenario, "worker-test")
    statuses = request("GET", "/dashboard/summary").json()["order_statuses"]
    assert set(statuses) == {"confirmed", "picking", "ready_to_ship"}
    assert {row["status"] for row in request("GET", "/dashboard/recent-orders").json()} == {"ready_to_ship"}


def test_filtered_csv_has_bom_formula_protection_and_all_rows(reports):
    scenario, _, _, _ = reports
    response = scenario[0]("GET", "/reports/sales/export", params={**PERIOD, "limit": 1, "offset": 1})
    assert response.status_code == 200, response.text
    assert "sales_report_" in response.headers["content-disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert len(rows) == 3
    assert "Организация-клиент" in rows[0]
    assert any(value.startswith("'  =СУММ") for row in rows[1:] for value in row)
    assert sorted(row[-1] for row in rows[1:]) == ["20,00", "60,00"]


def test_csv_releases_the_authentication_connection_before_streaming(scenario, monkeypatch):
    from backend.app.routers import reports as routes

    original = routes.stream_csv
    connections_at_start = []

    def observe_stream(engine, *args):
        connections_at_start.append(engine.pool.checkedout())
        yield from original(engine, *args)

    monkeypatch.setattr(routes, "stream_csv", observe_stream)
    assert scenario[0]("GET", "/reports/sales/export").status_code == 200
    assert connections_at_start == [0]


@pytest.mark.parametrize("role,allowed,forbidden", [
    ("manager-test", ["sales", "stocks", "top-products", "customers", "categories", "sales-dynamics"], ["low-stock", "receipts", "shipments", "movements"]),
    ("worker-test", ["stocks", "low-stock", "receipts", "shipments", "movements"], ["sales", "top-products", "customers", "categories", "sales-dynamics"]),
])
def test_report_permissions(scenario, role, allowed, forbidden):
    request = user_request(scenario, role)
    for report in allowed:
        assert request("GET", f"/reports/{report}").status_code == 200
        assert request("GET", f"/reports/{report}/export").status_code == 200
    for report in forbidden:
        assert request("GET", f"/reports/{report}").status_code == 403
        assert request("GET", f"/reports/{report}/export").status_code == 403
    data = request("GET", "/dashboard/summary").json()
    assert (data["sales"] is None) == (role == "worker-test")
    assert (data["suppliers"] is None) == (role == "manager-test")
    assert request("GET", "/dashboard/recent-movements").status_code == (403 if role == "manager-test" else 200)
    assert request("GET", "/reports/unknown/export").status_code == 422
