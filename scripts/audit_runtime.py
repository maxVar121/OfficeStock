"""Проверка чистого запуска, согласованности демоданных и планов PostgreSQL."""

from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.config import Settings
from backend.app.database import create_database_engine
from backend.app.models import GoodsReceipt, OrderStatusHistory, SalesOrder, Stock, StockMovement, User
from backend.app.schemas.reports import SalesFilters, StocksFilters
from backend.app.services import reports


BOOTSTRAP = """
import os
from unittest.mock import patch
from backend.app.create_user import main
with patch('getpass.getpass', return_value=os.environ['OFFICESTOCK_AUDIT_PASSWORD']):
    main()
"""

BALANCES = """
WITH journal AS (
    SELECT warehouse_id, product_id, SUM(quantity_delta) AS on_hand, SUM(reserved_delta) AS reserved
    FROM stock_movements GROUP BY warehouse_id, product_id
)
SELECT COUNT(*) FROM stocks
FULL JOIN journal USING (warehouse_id, product_id)
WHERE COALESCE(stocks.quantity_on_hand, 0) <> COALESCE(journal.on_hand, 0)
   OR COALESCE(stocks.quantity_reserved, 0) <> COALESCE(journal.reserved, 0)
"""

RESERVATIONS = """
WITH active_quantities AS (
    SELECT o.id AS sales_order_id, o.warehouse_id, i.product_id, i.quantity
    FROM sales_orders o JOIN sales_order_items i ON i.order_id = o.id
    WHERE o.status IN ('confirmed', 'picking', 'ready_to_ship')
), journal AS (
    SELECT sales_order_id, warehouse_id, product_id, SUM(reserved_delta) AS reserved
    FROM stock_movements WHERE sales_order_id IS NOT NULL GROUP BY sales_order_id, warehouse_id, product_id
)
SELECT COUNT(*) FROM active_quantities
FULL JOIN journal USING (sales_order_id, warehouse_id, product_id)
WHERE COALESCE(active_quantities.quantity, 0) <> COALESCE(journal.reserved, 0)
"""


def run(env, *args):
    subprocess.run([sys.executable, *args], cwd=ROOT, env=env, check=True)


def snapshot(engine):
    with Session(engine) as db:
        counts = tuple(db.scalar(select(func.count()).select_from(table)) for table in (
            User, SalesOrder, GoodsReceipt, StockMovement, OrderStatusHistory,
        ))
        balances = tuple(db.execute(select(
            Stock.product_id, Stock.warehouse_id, Stock.quantity_on_hand, Stock.quantity_reserved,
        ).order_by(Stock.warehouse_id, Stock.product_id)).tuples())
        assert db.connection().exec_driver_sql(BALANCES).scalar_one() == 0
        assert db.connection().exec_driver_sql(RESERVATIONS).scalar_one() == 0
        return counts, balances


def report_plans(engine):
    with Session(engine) as db:
        sales = reports.sales(SalesFilters())
        stocks = reports.stocks(db, StocksFilters())
        for label, statement in (
            ("sales.list", sales.rows.limit(10)), ("sales.totals", sales.totals),
            ("stocks.list", stocks.rows.limit(10)),
        ):
            sql = statement.compile(engine, compile_kwargs={"literal_binds": True})
            result = db.connection().exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}").scalar_one()[0]
            print(f"{label} | {result['Plan']['Node Type']} | {result['Plan']['Actual Rows']} строк | "
                  f"{result['Execution Time']:.3f} мс")


@contextmanager
def api_process(env):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:create_app", "--factory", "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env,
    )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=3, trust_env=False) as client:
            for _ in range(50):
                if process.poll() is not None:
                    raise RuntimeError("FastAPI завершился при запуске")
                try:
                    if client.get("/api/health/db").json()["status"] == "ok":
                        break
                except httpx.ConnectError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("Истекло ожидание доступности API")
            yield client
    finally:
        process.terminate()
        process.wait(timeout=10)


def main():
    name = f"officestock_audit_{uuid4().hex}"
    admin = create_database_engine(Settings())
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {name}")
    engine = create_database_engine(Settings(postgres_db=name))
    password = secrets.token_urlsafe(27)
    env = dict(os.environ, POSTGRES_DB=name, AUTH_JWT_SECRET=secrets.token_urlsafe(48),
               OFFICESTOCK_AUDIT_PASSWORD=password)
    env.pop("PGOPTIONS", None)
    try:
        run(env, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head")
        run(env, "-m", "alembic", "-c", "backend/alembic.ini", "check")
        run(env, "-c", BOOTSTRAP, "--username", "audit-admin")
        run(env, "-c", BOOTSTRAP, "--demo")
        run(env, "-m", "backend.app.seed_demo", "--orders-actor", "demo-admin")
        first = snapshot(engine)
        run(env, "-c", BOOTSTRAP, "--demo")
        run(env, "-m", "backend.app.seed_demo", "--orders-actor", "demo-admin")
        assert snapshot(engine) == first
        print(f"Демобаза | пользователи, заказы, поступления, движения и переходы: {first[0]}")
        report_plans(engine)
        with api_process(env) as client:
            roles = {"demo-admin": "admin", "demo-manager": "manager", "demo-warehouse": "warehouse_keeper"}
            sessions = {}
            for username, role in roles.items():
                response = client.post("/api/auth/login", json={"username": username, "password": password})
                auth = {"Authorization": f"Bearer {response.raise_for_status().json()['access_token']}"}
                assert client.get("/api/auth/me", headers=auth).raise_for_status().json()["role"] == role
                sessions[role] = auth
            assert client.get("/docs").status_code == 200
            allowed = client.get("/api/reports/sales", headers=sessions["admin"]).raise_for_status().json()
            invalid_origin = client.get("/api/health", headers={"Origin": "https://example.invalid"})
            assert "access-control-allow-origin" not in invalid_origin.headers
        with api_process(env) as client:
            assert client.get("/api/reports/sales", headers=sessions["admin"]).raise_for_status().json() == allowed
            assert snapshot(engine) == first
        print("Проверены миграции, повтор наполнения, три роли, Swagger, CORS и сохранность после перезапуска.")
    finally:
        engine.dispose()
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(f"DROP DATABASE {name}")
        admin.dispose()


if __name__ == "__main__":
    main()
