import os
from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models import SalesOrder
from backend.app.seed_demo import seed_demo


pytestmark = pytest.mark.skipif(
    os.getenv("OFFICESTOCK_TEST_POSTGRES") != "1",
    reason="Для интеграционных тестов нужен PostgreSQL и OFFICESTOCK_TEST_POSTGRES=1",
)


@pytest.fixture(scope="module")
def migrated_database(postgres_schema):
    with postgres_schema() as database:
        yield database


@pytest.fixture
def db(migrated_database):
    engine, schema = migrated_database
    with engine.connect() as connection:
        transaction = connection.begin()
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        try:
            yield connection
        finally:
            transaction.rollback()


def insert_id(db, sql, **parameters):
    return db.execute(text(sql + " RETURNING id"), parameters).scalar_one()


def sample_product(db):
    category = insert_id(db, "INSERT INTO categories (name) VALUES ('Тестовая категория')")
    return insert_id(
        db,
        "INSERT INTO products (sku, name, category_id, wholesale_price) "
        "VALUES ('TEST-001', 'Тестовый стол', :category, 100.05)",
        category=category,
    )


def sample_warehouse(db):
    return insert_id(db, "INSERT INTO warehouses (code, name) VALUES ('TEST', 'Тестовый склад')")


def sample_order(db, warehouse):
    customer = insert_id(db, "INSERT INTO customers (company_name) VALUES ('Тестовый клиент')")
    user = insert_id(
        db,
        "INSERT INTO users (username, password_hash, full_name, role) "
        "VALUES ('manager-test', 'unused-test-hash', 'Тестовый менеджер', 'manager')",
    )
    return insert_id(
        db,
        "INSERT INTO sales_orders (order_number, customer_id, warehouse_id, created_by) "
        "VALUES ('TEST-ORDER', :customer, :warehouse, :user)",
        customer=customer, warehouse=warehouse, user=user,
    )


def test_migration_creates_all_business_tables(migrated_database):
    engine, schema = migrated_database
    assert set(inspect(engine).get_table_names(schema=schema)) >= {
        "users", "categories", "products", "warehouses", "stocks", "customers",
        "suppliers", "sales_orders", "sales_order_items", "goods_receipts",
        "goods_receipt_items", "stock_movements",
    }


@pytest.mark.parametrize(("on_hand", "reserved"), [(-1, 0), (1, -1), (2, 3)])
def test_database_rejects_invalid_stock(db, on_hand, reserved):
    product = sample_product(db)
    warehouse = sample_warehouse(db)
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.execute(
            text("INSERT INTO stocks (product_id, warehouse_id, quantity_on_hand, quantity_reserved) "
                 "VALUES (:product, :warehouse, :on_hand, :reserved)"),
            dict(product=product, warehouse=warehouse, on_hand=on_hand, reserved=reserved),
        )
    assert error.value.orig.sqlstate == "23514"


def test_stock_is_unique_per_product_and_warehouse(db):
    parameters = dict(product=sample_product(db), warehouse=sample_warehouse(db))
    statement = text("INSERT INTO stocks (product_id, warehouse_id) VALUES (:product, :warehouse)")
    db.execute(statement, parameters)
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.execute(statement, parameters)
    assert error.value.orig.sqlstate == "23505"


def test_order_history_keeps_archived_product_and_original_price(db):
    product = sample_product(db)
    order = sample_order(db, sample_warehouse(db))
    db.execute(
        text("INSERT INTO sales_order_items (order_id, product_id, quantity, unit_price) "
             "VALUES (:order_id, :product, 3, 100.05)"),
        dict(order_id=order, product=product),
    )
    db.execute(
        text("UPDATE products SET is_active = false, wholesale_price = 999 WHERE id = :id"),
        {"id": product},
    )
    with Session(db, join_transaction_mode="create_savepoint") as session:
        saved_order = session.get(SalesOrder, order)
        assert saved_order is not None
        (item,) = saved_order.items
        assert item.product.is_active is False
        assert item.unit_price == Decimal("100.05")
        assert item.line_total == Decimal("300.15")
        assert isinstance(item.line_total, Decimal)

    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.execute(text("DELETE FROM products WHERE id = :id"), {"id": product})
    assert error.value.orig.sqlstate == "23503"


def test_order_rejects_unknown_status(db):
    order = sample_order(db, sample_warehouse(db))
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.execute(text("UPDATE sales_orders SET status = 'unknown' WHERE id = :id"), {"id": order})
    assert error.value.orig.sqlstate == "23514"


def test_user_rejects_unknown_role(db):
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.execute(text("INSERT INTO users (username, password_hash, full_name, role) "
                        "VALUES ('test-role', 'unused-test-hash', 'Тест', 'owner')"))
    assert error.value.orig.sqlstate == "23514"


def test_movement_and_receipt_items_reference_their_document(db):
    warehouse = sample_warehouse(db)
    product = sample_product(db)
    supplier = insert_id(db, "INSERT INTO suppliers (name) VALUES ('Тестовый поставщик')")
    user = insert_id(
        db, "INSERT INTO users (username, password_hash, full_name, role) "
        "VALUES ('warehouse-test', 'unused-test-hash', 'Тестовый кладовщик', 'warehouse_keeper')",
    )
    receipt = insert_id(
        db,
        "INSERT INTO goods_receipts (receipt_number, supplier_id, warehouse_id, created_by) "
        "VALUES ('TEST-RECEIPT', :supplier, :warehouse, :user)",
        supplier=supplier, warehouse=warehouse, user=user,
    )
    db.execute(
        text("INSERT INTO goods_receipt_items (receipt_id, product_id, quantity, purchase_price) "
             "VALUES (:receipt, :product, 2, 70.50)"),
        dict(receipt=receipt, product=product),
    )
    statement = text(
        "INSERT INTO stock_movements (goods_receipt_id, product_id, warehouse_id, movement_type, quantity_delta) "
        "VALUES (:receipt, :product, :warehouse, 'receipt', 2)"
    )
    db.execute(statement, dict(receipt=receipt, product=product, warehouse=warehouse))
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.execute(statement, dict(receipt=receipt + 1, product=product, warehouse=warehouse))
    assert error.value.orig.sqlstate == "23503"


def test_demo_seed_can_be_repeated_without_overwriting_edits(db):
    with Session(db, join_transaction_mode="create_savepoint") as session:
        seed_demo(session)
        session.commit()

    db.execute(text("UPDATE products SET name = 'Локальная правка' WHERE sku = 'DEMO-DESK-01'"))
    baseline = {
        table: db.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one()
        for table in ("categories", "products", "suppliers", "customers", "warehouses")
    }
    assert all(count > 0 for count in baseline.values())

    with Session(db, join_transaction_mode="create_savepoint") as session:
        seed_demo(session)
        session.commit()

    assert all(
        db.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one() == count
        for table, count in baseline.items()
    )
    assert db.execute(text("SELECT name FROM products WHERE sku = 'DEMO-DESK-01'")).scalar_one() == "Локальная правка"
