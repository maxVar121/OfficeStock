import asyncio
import os

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.main import create_app
from backend.app.seed_demo import seed_demo_orders
from backend.app.services import inventory
from test_auth import api, token_for
from test_catalog import separate_database
from test_warehouse import post, post_concurrently, receipt, scenario, stock
from test_warehouse import item as receipt_item


pytestmark = pytest.mark.skipif(
    os.getenv("OFFICESTOCK_TEST_POSTGRES") != "1", reason="Для тестов заказов нужен PostgreSQL"
)


@pytest.fixture
def customers(scenario):
    _, _, _, _, (_, _, engine, schema) = scenario
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        return tuple(connection.exec_driver_sql(
            "INSERT INTO customers (company_name) VALUES ('Клиент 1'), ('Клиент 2') RETURNING id"
        ).scalars())


def create_order(scenario, customer, *lines, request=None):
    admin, warehouse, _, _, _ = scenario
    call = request or admin
    response = call("POST", "/orders", json={
        "customer_id": customer, "warehouse_id": warehouse,
        "items": [{"product_id": product, "quantity": quantity} for product, quantity in lines],
    })
    assert response.status_code == 201, response.text
    return response.json()


def delivery(scenario, *lines):
    source = receipt(scenario, "ORDER-STOCK", *(receipt_item(product, quantity) for product, quantity in lines))
    response = post(scenario, source)
    assert response.status_code == 200, response.text


def act(scenario, order, action, *, request=None, **options):
    call = request or scenario[0]
    return call("POST", f"/orders/{order['id']}/{action}", **options)


def user_request(scenario, username):
    call = scenario[4][0]
    token = token_for(call, username)
    return lambda method, path, **options: call(method, path, token=token, **options)


def test_draft_price_snapshot_and_item_editing(scenario, customers):
    request, _, _, (first, second), _ = scenario
    draft = create_order(scenario, customers[0])
    path = f"/orders/{draft['id']}"
    assert draft["status"] == "draft"
    assert draft["created_at"] and draft["updated_at"]
    assert draft["confirmed_at"] is None and draft["shipped_at"] is None

    response = request("POST", f"{path}/items", json={"product_id": first, "quantity": 3})
    assert response.status_code == 201, response.text
    first_item = response.json()
    assert first_item["unit_price"] == "10.00" and first_item["line_total"] == "30.00"
    assert request("POST", f"{path}/items", json={"product_id": first, "quantity": 1}).status_code == 409
    assert request("PATCH", f"/products/{first}", json={"wholesale_price": "99.99"}).status_code == 200
    updated = request("PATCH", f"{path}/items/{first_item['id']}", json={"quantity": 2})
    assert updated.json()["line_total"] == "20.00"
    added = request("POST", f"{path}/items", json={"product_id": second, "quantity": 2})
    assert added.status_code == 201
    assert request("GET", path).json()["total_amount"] == "60.00"
    assert request("DELETE", f"{path}/items/{first_item['id']}").status_code == 204
    result = request("PATCH", path, json={"customer_id": customers[1], "comment": "Обновлён"})
    assert result.json()["total_amount"] == "40.00"
    assert result.json()["comment"] == "Обновлён"
    assert result.json()["updated_at"] > draft["updated_at"]
    assert request("PATCH", path, json={"total_amount": "0.01", "status": "shipped"}).status_code == 422


def test_order_list_contains_item_count_and_customer_for_the_visible_page(scenario, customers):
    request, _, _, (first, second), _ = scenario
    order = create_order(scenario, customers[0], (first, 2), (second, 3))
    data = request("GET", "/orders", params={"q": order["order_number"], "limit": 1})
    assert data.status_code == 200
    row, = data.json()
    assert row["item_count"] == 2 and row["customer_name"] == "Клиент 1"
    assert "items" not in row
    assert stock(scenario, first)["quantity_reserved"] == 0


def test_lifecycle_and_audit(scenario, customers):
    request, _, _, (first, second), (_, users, _, _) = scenario
    delivery(scenario, (first, 12), (second, 5))
    manager = user_request(scenario, "manager-test")
    keeper = user_request(scenario, "worker-test")
    order = create_order(scenario, customers[0], (first, 3), (second, 2), request=manager)
    path = f"/orders/{order['id']}"
    assert keeper("GET", path).status_code == 404
    assert act(scenario, order, "ship").status_code == 409
    confirmed = act(scenario, order, "confirm", request=manager)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["confirmed_at"]
    assert stock(scenario, first)["quantity_reserved"] == 3
    assert stock(scenario, second)["quantity_reserved"] == 2
    assert keeper("GET", path).json()["items"][0]["product_id"] == first
    assert act(scenario, order, "confirm").status_code == 409
    assert request("PATCH", path, json={"comment": "Поздно"}).status_code == 409
    assert request("POST", f"{path}/items", json={"product_id": first, "quantity": 1}).status_code == 409
    assert act(scenario, order, "complete-picking", request=keeper).status_code == 409
    assert act(scenario, order, "start-picking", request=manager).status_code == 403
    assert act(scenario, order, "start-picking", request=keeper).json()["status"] == "picking"
    assert act(scenario, order, "complete-picking", request=keeper).json()["status"] == "ready_to_ship"
    assert stock(scenario, first)["quantity_reserved"] == 3
    assert stock(scenario, first)["quantity_on_hand"] == 12
    shipped = act(scenario, order, "ship", request=keeper)
    assert shipped.json()["status"] == "shipped"
    assert shipped.json()["shipped_at"]
    assert stock(scenario, first)["quantity_on_hand"] == 9
    assert stock(scenario, first)["quantity_reserved"] == 0
    assert stock(scenario, second)["quantity_on_hand"] == 3
    assert act(scenario, order, "ship", request=keeper).status_code == 409
    assert act(scenario, order, "cancel", json={"reason": "Поздно"}).status_code == 409
    history = request("GET", f"{path}/history").json()
    assert [(row["previous_status"], row["new_status"], row["changed_by"]) for row in history] == [
        ("draft", "confirmed", users["manager-test"]),
        ("confirmed", "picking", users["worker-test"]),
        ("picking", "ready_to_ship", users["worker-test"]),
        ("ready_to_ship", "shipped", users["worker-test"]),
    ]
    assert all(row["changed_at"] for row in history)


def test_confirmation_rejects_empty_inactive_and_rolls_back_shortage(scenario, customers):
    request, _, _, (first, second), _ = scenario
    delivery(scenario, (first, 5), (second, 1))
    empty = create_order(scenario, customers[0])
    assert act(scenario, empty, "confirm").status_code == 409
    shortage = create_order(scenario, customers[0], (first, 2), (second, 2))
    assert act(scenario, shortage, "confirm").status_code == 409
    assert stock(scenario, first)["quantity_reserved"] == 0
    assert stock(scenario, second)["quantity_reserved"] == 0
    assert request("GET", f"/orders/{shortage['id']}/history").json() == []
    inactive = create_order(scenario, customers[0], (second, 1))
    assert request("PATCH", f"/products/{second}/archive").status_code == 200
    assert act(scenario, inactive, "confirm").status_code == 409
    assert stock(scenario, second)["quantity_reserved"] == 0


@pytest.mark.parametrize("steps", [
    (), ("confirm",), ("confirm", "start-picking"), ("confirm", "start-picking", "complete-picking"),
])
def test_cancellation_releases_only_this_order_and_records_reason(scenario, customers, steps):
    request, _, _, (first, _), _ = scenario
    delivery(scenario, (first, 10))
    other = create_order(scenario, customers[1], (first, 2))
    assert act(scenario, other, "confirm").status_code == 200
    order = create_order(scenario, customers[0], (first, 3))
    for step in steps:
        assert act(scenario, order, step).status_code == 200
    assert act(scenario, order, "cancel", json={"reason": "  Клиент отказался  "}).json()["status"] == "cancelled"
    assert stock(scenario, first)["quantity_reserved"] == 2
    assert stock(scenario, first)["quantity_on_hand"] == 10
    history = request("GET", f"/orders/{order['id']}/history").json()
    assert history[-1]["comment"] == "Клиент отказался"
    movements = request("GET", "/warehouse/movements", params={"movement_type": "release"}).json()
    assert [row["sales_order_id"] for row in movements] == ([order["id"]] if steps else [])
    assert act(scenario, order, "cancel", json={"reason": "Повтор"}).status_code == 409
    assert act(scenario, order, "ship").status_code == 409


def test_ready_order_cannot_ship_another_orders_reserve(scenario, customers):
    request, _, _, (first, _), (_, _, engine, schema) = scenario
    delivery(scenario, (first, 7))
    owner = create_order(scenario, customers[0], (first, 4))
    assert act(scenario, owner, "confirm").status_code == 200
    unrelated = create_order(scenario, customers[0], (first, 3))
    # Имитируем запись прежней версии без собственного резерва.
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        connection.execute(text(
            "UPDATE sales_orders SET status = 'ready_to_ship' WHERE id = :id"
        ), {"id": unrelated["id"]})
    assert act(scenario, unrelated, "ship").status_code == 409
    balance = stock(scenario, first)
    assert (balance["quantity_on_hand"], balance["quantity_reserved"]) == (7, 4)
    assert request("GET", f"/orders/{unrelated['id']}/history").json() == []


def test_legacy_extra_reserve_blocks_shipment_and_is_fully_released_on_cancel(scenario, customers):
    _, warehouse, _, (first, second), (_, users, engine, schema) = scenario
    delivery(scenario, (first, 8), (second, 8))
    order = create_order(scenario, customers[0], (first, 2))
    assert act(scenario, order, "confirm").status_code == 200
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        inventory.reserve(db, warehouse, first, 1, order["id"], users["admin-test"])
        inventory.reserve(db, warehouse, second, 2, order["id"], users["admin-test"])
    assert act(scenario, order, "start-picking").status_code == 200
    assert act(scenario, order, "complete-picking").status_code == 200
    assert act(scenario, order, "ship").status_code == 409
    assert act(scenario, order, "cancel", json={"reason": "Проверка старого заказа"}).status_code == 200
    assert stock(scenario, first)["quantity_reserved"] == 0
    assert stock(scenario, second)["quantity_reserved"] == 0


def test_client_history_filters_pagination_and_permissions(scenario, customers):
    request, _, _, (first, _), (anonymous, *_) = scenario
    low = create_order(scenario, customers[0], (first, 1))
    high = create_order(scenario, customers[0], (first, 5))
    create_order(scenario, customers[1], (first, 9))
    manager = user_request(scenario, "manager-test")
    keeper = user_request(scenario, "worker-test")
    assert anonymous("GET", "/orders").status_code == 401
    assert keeper("POST", "/orders", json={"customer_id": customers[0]}).status_code == 403
    assert keeper("GET", "/orders").json() == []
    assert keeper("PATCH", f"/orders/{low['id']}", json={"customer_id": customers[1]}).status_code == 403
    history_path = f"/customers/{customers[0]}/orders"
    filters = {"sort_by": "total_amount", "sort_order": "desc", "status": "draft", "limit": 1}
    assert [row["id"] for row in manager("GET", history_path, params=filters).json()] == [high["id"]]
    filters["offset"] = 1
    assert [row["id"] for row in manager("GET", history_path, params=filters).json()] == [low["id"]]
    assert manager("GET", "/customers/999999/orders").status_code == 404
    assert keeper("GET", history_path).status_code == 403
    results = request("GET", "/orders", params={"q": low["order_number"], "date_from": "2024-01-01T00:00:00Z"})
    assert [row["id"] for row in results.json()] == [low["id"]]


def test_concurrent_confirmation_and_ship_cancel(scenario, customers):
    request, _, _, (first, second), _ = scenario
    delivery(scenario, (first, 5), (second, 8))
    left = create_order(scenario, customers[0], (first, 4))
    right = create_order(scenario, customers[1], (first, 4))
    assert post_concurrently(
        scenario, f"orders/{left['id']}/confirm", f"orders/{right['id']}/confirm"
    ) == [200, 409]
    assert stock(scenario, first)["quantity_reserved"] == 4

    order = create_order(scenario, customers[0], (second, 3))
    path = f"orders/{order['id']}"
    assert post_concurrently(scenario, f"{path}/confirm", f"{path}/confirm") == [200, 409]
    assert stock(scenario, second)["quantity_reserved"] == 3
    assert act(scenario, order, "start-picking").status_code == 200
    assert act(scenario, order, "complete-picking").status_code == 200
    assert post_concurrently(scenario, f"{path}/ship", f"{path}/cancel", data={"reason": "Конкурентная отмена"}) == [200, 409]
    final = request("GET", f"/{path}").json()["status"]
    assert final in {"cancelled", "shipped"}
    balance = stock(scenario, second)
    assert balance["quantity_reserved"] == 0
    assert balance["quantity_on_hand"] == (5 if final == "shipped" else 8)


def test_concurrent_number_generation(scenario, customers):
    request = scenario[0]
    assert post_concurrently(scenario, "orders", "orders", data={"customer_id": customers[0]}) == [201, 201]
    orders = request("GET", "/orders").json()
    assert len(orders) == 2
    assert len({order["order_number"] for order in orders}) == 2


def test_shipment_rolls_back_earlier_item_when_later_reserve_is_missing(scenario, customers):
    request, warehouse, _, (first, second), (_, users, engine, schema) = scenario
    delivery(scenario, (first, 6), (second, 6))
    order = create_order(scenario, customers[0], (first, 2), (second, 2))
    for action in ("confirm", "start-picking", "complete-picking"):
        assert act(scenario, order, action).status_code == 200
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        inventory.release(db, warehouse, second, 2, order["id"], users["admin-test"])
    assert act(scenario, order, "ship").status_code == 409
    balance = stock(scenario, first)
    assert (balance["quantity_on_hand"], balance["quantity_reserved"]) == (6, 2)
    detail = request("GET", f"/orders/{order['id']}").json()
    assert detail["status"] == "ready_to_ship" and detail["shipped_at"] is None
    assert request("GET", "/warehouse/movements", params={"movement_type": "shipment"}).json() == []


def test_concurrent_draft_edit_and_confirmation_reserve_the_final_quantity(scenario, customers):
    request, _, _, (first, _), _ = scenario
    delivery(scenario, (first, 10))
    order = create_order(scenario, customers[0], (first, 2))
    path = f"/api/orders/{order['id']}"
    item_path = f"{path}/items/{order['items'][0]['id']}"
    token = token_for(scenario[4][0])

    async def perform():
        app = create_app()
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver",
                headers={"Authorization": f"Bearer {token}"},
            ) as client:
                return await asyncio.wait_for(asyncio.gather(
                    client.post(f"{path}/confirm"),
                    client.patch(item_path, json={"quantity": 4}),
                ), timeout=20)

    confirmed, edited = asyncio.run(perform())
    assert confirmed.status_code == 200
    assert edited.status_code in {200, 409}
    detail = request("GET", f"/orders/{order['id']}").json()
    assert detail["items"][0]["quantity"] == (4 if edited.status_code == 200 else 2)
    assert stock(scenario, first)["quantity_reserved"] == detail["items"][0]["quantity"]


def test_demo_orders_use_all_statuses_and_do_not_repeat_stock_changes(scenario):
    request, _, _, _, (_, _, engine, schema) = scenario
    snapshots = []
    for _ in range(2):
        with Session(engine) as db, db.begin():
            db.connection().exec_driver_sql(f"SET LOCAL search_path TO {schema}")
            seed_demo_orders(db, "admin-test")
        orders = request("GET", "/orders", params={"q": "DEMO-ORDER"}).json()
        stocks = request("GET", "/warehouse/stocks", params={"q": "DEMO-DESK-01"}).json()
        movements = request("GET", "/warehouse/movements").json()
        snapshots.append((orders, stocks, movements))

    assert snapshots[0] == snapshots[1]
    orders, stocks, movements = snapshots[0]
    assert len(orders) == 10 and len({order["customer_id"] for order in orders}) >= 4
    assert {order["status"] for order in orders} == {
        "draft", "confirmed", "picking", "ready_to_ship", "shipped", "cancelled",
    }
    assert stocks[0]["quantity_on_hand"] == 17 and stocks[0]["quantity_reserved"] == 6
    assert any(row["movement_type"] == "shipment" and row["sales_order_id"] for row in movements)
