import asyncio
import os

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.main import create_app
from backend.app.seed_demo import seed_demo_stock
from backend.app.services import inventory
from backend.app.services.directory import DirectoryError
from test_auth import api, token_for
from test_catalog import separate_database


pytestmark = pytest.mark.skipif(
    os.getenv("OFFICESTOCK_TEST_POSTGRES") != "1", reason="Для тестов склада нужен PostgreSQL"
)


@pytest.fixture
def scenario(api):
    call, users, engine, schema = api
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        warehouse = connection.execute(text(
            "INSERT INTO warehouses (code, name) VALUES ('MAIN', 'Склад') "
            "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name RETURNING id"
        )).scalar_one()
        supplier = connection.execute(text(
            "INSERT INTO suppliers (name) VALUES ('Складской поставщик') RETURNING id"
        )).scalar_one()
        category = connection.execute(text(
            "INSERT INTO categories (name) VALUES ('Складская мебель') RETURNING id"
        )).scalar_one()
        products = list(connection.execute(text(
            "INSERT INTO products (sku, name, category_id, wholesale_price, min_stock) "
            "VALUES ('TABLE-01', 'Стол', :category, 10, 3), ('CHAIR-01', 'Кресло', :category, 20, 1) "
            "RETURNING id"
        ), {"category": category}).scalars())
    admin = token_for(call)
    return (
        lambda method, path, **kwargs: call(method, path, token=admin, **kwargs),
        warehouse, supplier, products, api,
    )


def item(product_id, quantity=6, price="12.35"):
    return {"product_id": product_id, "quantity": quantity, "purchase_price": price}


def receipt(scenario, number, *items):
    request, warehouse, supplier, _, _ = scenario
    response = request("POST", "/receipts", json={
        "receipt_number": number, "warehouse_id": warehouse, "supplier_id": supplier,
        "items": list(items), "comment": "Проверка",
    })
    assert response.status_code == 201, response.text
    return response.json()


def post(scenario, document):
    return scenario[0]("POST", f"/receipts/{document['id']}/post")


def stock(scenario, product_id):
    response = scenario[0]("GET", f"/warehouse/stocks/{product_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_zero_stock_and_search_filters(scenario):
    request, _, _, products, _ = scenario
    assert stock(scenario, products[0])["quantity_available"] == 0
    response = request("GET", "/warehouse/stocks", params={"q": "стол", "out_of_stock": True, "limit": 1})
    assert response.status_code == 200
    assert [row["product_id"] for row in response.json()] == products[:1]
    assert len(request("GET", "/warehouse/low-stock").json()) == 2


def test_catalog_availability_comes_from_main_stock_on_the_requested_page(scenario):
    request, _, _, (first, _), _ = scenario
    document = receipt(scenario, "NINE-STOCK", item(first, 5))
    assert post(scenario, document).status_code == 200
    reply = request("GET", "/products", params={"include_availability": True, "q": "TABLE-01", "limit": 1})
    assert reply.status_code == 200, reply.text
    row, = reply.json()
    assert (row["id"], row["quantity_available"]) == (first, 5)
    zeros = request("GET", "/products", params={"include_availability": True, "q": "CHAIR-01"}).json()
    assert zeros[0]["quantity_available"] == 0


def test_category_counts_include_all_catalog_items(scenario):
    request = scenario[0]
    reply = request("GET", "/categories", params={"limit": 1})
    assert reply.status_code == 200
    row, = reply.json()
    assert row["name"] == "Складская мебель" and row["product_count"] == 2


def test_draft_edit_post_and_audit(scenario):
    request, warehouse, supplier, products, api = scenario
    first, second = products
    draft = receipt(scenario, "R-1", item(first), item(second, 2))
    assert draft["status"] == "draft"
    assert draft["posted_at"] is None
    assert stock(scenario, first)["quantity_on_hand"] == 0
    path = f"/receipts/{draft['id']}"
    updated = request("PATCH", path, json={"items": [item(first, 3, "12.35")], "comment": None})
    assert updated.status_code == 200, updated.text
    assert updated.json()["total_amount"] == "37.05"
    assert len(updated.json()["items"]) == 1
    updated = request("PATCH", path, json={"items": [item(second, 2, "50.05"), item(first, 3)]})
    assert updated.status_code == 200, updated.text
    posted = post(scenario, draft)
    assert posted.status_code == 200, posted.text
    data = posted.json()
    assert data["status"] == "posted"
    assert data["posted_at"] and data["posted_by"] == api[1]["admin-test"]
    assert data["total_amount"] == "137.15"
    assert stock(scenario, first)["quantity_on_hand"] == 3
    assert stock(scenario, second)["quantity_on_hand"] == 2
    assert [row["product_id"] for row in request("GET", "/warehouse/low-stock").json()] == [first]
    movements = request("GET", "/warehouse/movements", params={
        "product_id": first, "warehouse_id": warehouse, "movement_type": "receipt"
    }).json()
    assert len(movements) == 1
    assert movements[0]["goods_receipt_id"] == draft["id"]
    assert movements[0]["performed_by"] == api[1]["admin-test"]
    assert movements[0]["quantity_delta"] == 3
    assert movements[0]["reason"] == "Проведение поступления"
    results = request("GET", "/receipts", params={"q": "r-1", "supplier_id": supplier, "status": "posted"})
    assert [row["id"] for row in results.json()] == [draft["id"]]
    assert request("GET", path).json()["status"] == "posted"
    assert post(scenario, draft).status_code == 409
    assert request("PATCH", path, json={"comment": "Поздно"}).status_code == 409
    assert request("POST", f"{path}/cancel").status_code == 409


def test_empty_invalid_and_cancelled_documents(scenario):
    request, warehouse, supplier, products, _ = scenario
    draft = receipt(scenario, "EMPTY")
    assert post(scenario, draft).status_code == 409
    response = request("PATCH", f"/receipts/{draft['id']}", json={"items": [item(products[0], 0)]})
    assert response.status_code == 422
    invalid = request("POST", "/receipts", json={
        "receipt_number": "INVALID", "warehouse_id": warehouse, "supplier_id": supplier,
        "items": [item(products[0]), item(products[0])],
    })
    assert invalid.status_code == 422
    cancelled = request("POST", f"/receipts/{draft['id']}/cancel")
    assert cancelled.json()["status"] == "cancelled"
    assert post(scenario, draft).status_code == 409
    assert stock(scenario, products[0])["quantity_on_hand"] == 0


def test_posting_rejects_legacy_invalid_price(scenario):
    request, _, _, (first, _), (_, _, engine, schema) = scenario
    draft = receipt(scenario, "BAD-PRICE", item(first))
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        connection.execute(
            text("UPDATE goods_receipt_items SET purchase_price = 'NaN' WHERE receipt_id = :receipt"),
            {"receipt": draft["id"]},
        )
    assert post(scenario, draft).status_code == 422
    assert request("GET", "/warehouse/movements", params={"product_id": first}).json() == []


def test_posting_failure_rolls_back_first_item_and_its_movement(scenario):
    request, _, _, (first, second), _ = scenario
    assert post(scenario, receipt(scenario, "FULL", item(second, 2147483647))).status_code == 200
    document = receipt(scenario, "ROLLBACK", item(first, 5), item(second, 1))
    assert post(scenario, document).status_code == 409
    assert stock(scenario, first)["quantity_on_hand"] == 0
    assert stock(scenario, second)["quantity_on_hand"] == 2147483647
    assert request("GET", f"/receipts/{document['id']}").json()["status"] == "draft"
    assert request("GET", "/warehouse/movements", params={"product_id": first}).json() == []


def test_manual_operations_and_movement_history(scenario):
    request, warehouse, _, (first, _), _ = scenario
    assert post(scenario, receipt(scenario, "DELIVERY", item(first))).status_code == 200
    data = {"product_id": first, "warehouse_id": warehouse, "reason": "Повреждение"}
    assert request("POST", "/warehouse/write-offs", json={**data, "quantity": 2}).status_code == 201
    assert request("POST", "/warehouse/write-offs", json={**data, "quantity": 5}).status_code == 409
    assert request("POST", "/warehouse/adjustments", json={**data, "quantity_on_hand": 1}).status_code == 201
    assert request("POST", "/warehouse/adjustments", json={**data, "quantity_on_hand": 1}).status_code == 409
    assert stock(scenario, first)["quantity_available"] == 1
    assert request("POST", "/warehouse/write-offs", json={**data, "quantity": 1, "reason": " "}).status_code == 422
    result = request("GET", "/warehouse/movements", params={
        "product_id": first, "date_from": "2020-01-01T00:00:00Z", "date_to": "2100-01-01T00:00:00Z",
        "sort_order": "asc",
    })
    assert [row["movement_type"] for row in result.json()] == ["receipt", "write_off", "adjustment"]


def test_reserved_operations_use_order_attribution_and_protect_available_stock(scenario):
    request, warehouse, _, (first, _), (call, users, engine, schema) = scenario
    assert post(scenario, receipt(scenario, "RESERVE", item(first, 8))).status_code == 200
    actor = users["admin-test"]
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        customer = connection.execute(text(
            "INSERT INTO customers (company_name) VALUES ('Покупатель') RETURNING id"
        )).scalar_one()
        orders = list(connection.execute(text(
            "INSERT INTO sales_orders (order_number, customer_id, warehouse_id, created_by) "
            "VALUES ('A', :customer, :warehouse, :actor), ('B', :customer, :warehouse, :actor) RETURNING id"
        ), dict(customer=customer, warehouse=warehouse, actor=actor)).scalars())
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        transaction_started = db.scalar(text("SELECT transaction_timestamp()"))
        reservation = inventory.reserve(db, warehouse, first, 5, orders[0], actor)
        assert reservation.created_at > transaction_started
        with pytest.raises(DirectoryError, match="остат"):
            inventory.reserve(db, warehouse, first, 4, orders[1], actor)
        with pytest.raises(DirectoryError, match="резерв"):
            inventory.ship(db, warehouse, first, 1, orders[1], actor)
        inventory.release(db, warehouse, first, 1, orders[0], actor)
        inventory.ship(db, warehouse, first, 2, orders[0], actor)

    current = stock(scenario, first)
    assert (current["quantity_on_hand"], current["quantity_reserved"], current["quantity_available"]) == (6, 2, 4)
    data = {"product_id": first, "warehouse_id": warehouse, "reason": "Пересчёт"}
    assert request("POST", "/warehouse/adjustments", json={**data, "quantity_on_hand": 1}).status_code == 409
    assert request("POST", "/warehouse/write-offs", json={**data, "quantity": 5}).status_code == 409
    history = request("GET", "/warehouse/movements", params={"product_id": first}).json()
    assert [row["reserved_delta"] for row in history[:3]] == [-2, -1, 5]
    assert request("POST", "/warehouse/reservations", json=data).status_code == 404


def test_permissions(scenario):
    request, warehouse, supplier, (first, _), (call, *_) = scenario
    manager = token_for(call, "manager-test")
    keeper = token_for(call, "worker-test")
    assert call("GET", "/warehouse/stocks", token=manager).status_code == 200
    assert call("GET", "/warehouse/low-stock", token=manager).status_code == 200
    assert call("GET", "/warehouse/movements", token=manager).status_code == 403
    assert call("POST", "/warehouse/adjustments", token=manager, json={
        "warehouse_id": warehouse, "product_id": first, "quantity_on_hand": 1, "reason": "Пересчёт",
    }).status_code == 403
    response = call("POST", "/receipts", token=keeper, json={
        "warehouse_id": warehouse, "supplier_id": supplier, "receipt_number": "KEEPER", "items": [item(first)],
    })
    assert response.status_code == 201
    assert call("POST", f"/receipts/{response.json()['id']}/post", token=keeper).status_code == 200
    assert call("GET", "/warehouse/movements", token=keeper).status_code == 200
    assert call("GET", "/warehouse/stocks").status_code == 401


def post_concurrently(scenario, first, second, *, data=None):
    token = token_for(scenario[4][0])

    async def perform():
        app = create_app()
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver/api/",
                headers={"Authorization": f"Bearer {token}"},
            ) as client:
                responses = await asyncio.wait_for(
                    asyncio.gather(client.post(first, json=data), client.post(second, json=data)),
                    timeout=20,
                )
                return sorted(response.status_code for response in responses)

    return asyncio.run(perform())


def test_concurrent_posting_of_same_receipt(scenario):
    first = scenario[3][0]
    draft = receipt(scenario, "RACE", item(first))
    path = f"receipts/{draft['id']}/post"
    assert post_concurrently(scenario, path, path) == [200, 409]
    assert stock(scenario, first)["quantity_on_hand"] == 6


def test_concurrent_creation_and_write_off_on_same_stock(scenario):
    _, warehouse, _, (first, _), _ = scenario
    left = receipt(scenario, "RACE-LEFT", item(first, 2))
    right = receipt(scenario, "RACE-RIGHT", item(first, 2))
    assert post_concurrently(
        scenario, f"receipts/{left['id']}/post", f"receipts/{right['id']}/post"
    ) == [200, 200]
    data = {"product_id": first, "warehouse_id": warehouse, "quantity": 3, "reason": "Повреждение"}

    path = "warehouse/write-offs"
    assert post_concurrently(scenario, path, path, data=data) == [201, 409]
    assert stock(scenario, first)["quantity_on_hand"] == 1


def test_demo_warehouse_posts_once_through_receipt_service(scenario):
    request, _, _, _, (_, users, engine, schema) = scenario
    for _ in range(2):
        with Session(engine) as db, db.begin():
            db.connection().exec_driver_sql(f"SET LOCAL search_path TO {schema}")
            seed_demo_stock(db, "worker-test")

    docs = request("GET", "/receipts", params={"q": "DEMO-RECEIPT", "status": "posted"}).json()
    assert len(docs) == 2
    assert all(row["posted_by"] == users["worker-test"] for row in docs)
    stocks = request("GET", "/warehouse/stocks", params={"q": "DEMO-DESK-01"}).json()
    assert stocks[0]["quantity_on_hand"] == 20
    low = request("GET", "/warehouse/low-stock", params={"q": "DEMO-CABINET-01"}).json()
    assert low[0]["quantity_available"] == 2 and low[0]["min_stock"] >= 2
    assert request("GET", "/warehouse/stocks", params={
        "q": "DEMO-PART-02", "out_of_stock": True,
    }).json()[0]["quantity_available"] == 0
