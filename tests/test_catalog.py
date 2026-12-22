import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import Settings
from backend.app.database import create_database_engine
from backend.app.seed_demo import seed_demo
from test_auth import api, token_for


pytestmark = pytest.mark.skipif(
    os.getenv("OFFICESTOCK_TEST_POSTGRES") != "1", reason="Для тестов API нужен PostgreSQL"
)


@pytest.fixture(scope="module", autouse=True)
def separate_database():
    settings = Settings()
    database = f"officestock_catalog_test_{uuid4().hex}"
    engine = create_database_engine(settings)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {database}")
    try:
        with pytest.MonkeyPatch.context() as environment:
            environment.setenv("POSTGRES_DB", database)
            yield
    finally:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(f"DROP DATABASE {database}")
        engine.dispose()


@pytest.fixture
def admin(api):
    call = api[0]
    token = token_for(call)
    return lambda method, path, **options: call(method, path, token=token, **options)


def create(admin, collection, **data):
    response = admin("POST", f"/{collection}", json=data)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def product(category, **changes):
    return {"sku": "D-01", "name": "Стол", "category_id": category,
            "wholesale_price": "120.50", **changes}


def test_category_crud_and_unique_name(admin):
    key = create(admin, "categories", name="Столы", description="Описание")
    assert admin("POST", "/categories", json={"name": "Столы"}).status_code == 409
    assert admin("PATCH", f"/categories/{key}", json={"name": "Мебель"}).status_code == 200
    assert admin("GET", f"/categories/{key}").json()["name"] == "Мебель"
    assert len(admin("GET", "/categories").json()) == 1
    assert admin("DELETE", f"/categories/{key}").status_code == 204
    assert admin("GET", f"/categories/{key}").status_code == 404


def test_product_creation_update_and_conflicts(admin):
    category = create(admin, "categories", name="Столы")
    key = create(admin, "products", **product(category))
    assert admin("POST", "/products", json=product(category)).status_code == 409
    assert admin("POST", "/products", json=product(99999)).status_code == 404
    assert admin("POST", "/products", json=product(category, wholesale_price="-1")).status_code == 422
    assert admin("POST", "/products", json=product(category, min_stock=-1)).status_code == 422
    response = admin("PATCH", f"/products/{key}", json={"color": "Белый", "wholesale_price": "88.05"})
    assert response.status_code == 200
    assert response.json()["wholesale_price"] == "88.05"
    assert admin("GET", f"/products/{key}").json()["color"] == "Белый"
    assert admin("PATCH", f"/products/{key}", json={"quantity_on_hand": 20}).status_code == 422
    assert admin("DELETE", f"/categories/{category}").status_code == 409


def test_product_search_filters_pagination_and_archive(admin):
    category = create(admin, "categories", name="Столы")
    other = create(admin, "categories", name="Кресла")
    first = create(admin, "products", **product(category, name="Стол Альфа"))
    second = create(admin, "products", **product(category, sku="D-02", name="Стол Бета", wholesale_price="200"))
    create(admin, "products", **product(other, sku="C-01", name="Кресло"))
    assert [row["id"] for row in admin("GET", "/products", params={"q": "d-02"}).json()] == [second]
    items = admin("GET", "/products", params={
        "q": "стол", "category_id": category, "min_price": "100", "max_price": "220",
        "sort_by": "price", "sort_order": "desc", "limit": 1, "offset": 1,
    }).json()
    assert [row["id"] for row in items] == [first]
    assert admin("GET", "/products", params={"min_price": 5, "max_price": 1}).status_code == 422
    assert admin("GET", "/products", params={"sort_by": "id", "limit": 0}).status_code == 422
    assert admin("PATCH", f"/products/{first}/archive").json()["is_active"] is False
    assert [row["id"] for row in admin("GET", "/products", params={"is_active": False}).json()] == [first]
    assert admin("DELETE", f"/products/{first}").status_code == 405
    assert admin("PATCH", f"/products/{first}/restore").json()["is_active"] is True


def test_customers_and_suppliers(admin):
    customer = create(admin, "customers", company_name="Бюро Север", inn="7707083893")
    supplier = create(admin, "suppliers", name="Фабрика")
    assert admin("POST", "/customers", json={"company_name": "Компания", "inn": "7707083894"}).status_code == 422
    assert admin("PATCH", f"/customers/{customer}", json={"email": "wrong"}).status_code == 422
    assert admin("PATCH", f"/customers/{customer}", json={"email": "office@example.com"}).status_code == 200
    assert admin("PATCH", f"/suppliers/{supplier}", json={"name": "Фабрика Центр"}).status_code == 200
    assert admin("GET", "/customers", params={"q": "770708", "limit": 1}).json()[0]["id"] == customer
    assert admin("GET", "/customers", params={"q": "север"}).json()[0]["id"] == customer
    assert admin("GET", "/suppliers", params={"q": "центр"}).json()[0]["id"] == supplier
    for collection, key in (("customers", customer), ("suppliers", supplier)):
        assert admin("GET", f"/{collection}/{key}").status_code == 200
        assert admin("DELETE", f"/{collection}/{key}").status_code == 204


def test_linked_partners_cannot_be_deleted(admin, api):
    customer = create(admin, "customers", company_name="Покупатель")
    supplier = create(admin, "suppliers", name="Поставщик")
    _, users, engine, schema = api
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        warehouse = connection.execute(text(
            "INSERT INTO warehouses (code, name) VALUES ('TEST', 'Склад') RETURNING id"
        )).scalar_one()
        connection.execute(text(
            "INSERT INTO sales_orders (order_number, customer_id, warehouse_id, created_by) "
            "VALUES ('O', :partner, :warehouse, :employee)"
        ), dict(partner=customer, warehouse=warehouse, employee=users["admin-test"]))
        connection.execute(text(
            "INSERT INTO goods_receipts (receipt_number, supplier_id, warehouse_id, created_by) "
            "VALUES ('R', :partner, :warehouse, :employee)"
        ), dict(partner=supplier, warehouse=warehouse, employee=users["admin-test"]))
    assert admin("DELETE", f"/customers/{customer}").status_code == 409
    assert admin("DELETE", f"/suppliers/{supplier}").status_code == 409


def test_permissions_are_enforced(api):
    call = api[0]
    manager = token_for(call, "manager-test")
    warehouse = token_for(call, "worker-test")
    assert call("GET", "/products").status_code == 401
    assert call("GET", "/categories", token=manager).status_code == 200
    assert call("GET", "/products", token=warehouse).status_code == 200
    assert call("POST", "/categories", token=manager, json={"name": "Столы"}).status_code == 403
    assert call("GET", "/suppliers", token=warehouse).status_code == 200
    assert call("POST", "/suppliers", token=warehouse, json={"name": "Фабрика"}).status_code == 403
    assert call("GET", "/customers", token=warehouse).status_code == 403
    created = call("POST", "/customers", token=manager, json={"company_name": "Бюро"})
    assert created.status_code == 201
    path = f"/customers/{created.json()['id']}"
    assert call("PATCH", path, token=manager, json={"company_name": "Север"}).status_code == 200
    assert call("DELETE", path, token=manager).status_code == 403


def test_demo_seed_provides_complete_catalog_without_stock_changes(api):
    _, _, engine, schema = api
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        with Session(connection) as session:
            seed_demo(session)
            seed_demo(session)
            session.flush()
        assert connection.exec_driver_sql("SELECT count(*) FROM categories").scalar_one() == 8
        assert connection.exec_driver_sql("SELECT count(*) FROM products").scalar_one() == 24
        assert connection.exec_driver_sql("SELECT count(*) FROM customers").scalar_one() == 6
        assert connection.exec_driver_sql("SELECT count(*) FROM suppliers").scalar_one() == 4
        assert connection.exec_driver_sql("SELECT count(*) FROM stocks").scalar_one() == 0
