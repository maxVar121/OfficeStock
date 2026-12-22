"""Запускает браузерные проверки на отдельной базе OfficeStock."""

import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.config import Settings
from backend.app.database import create_database_engine
from backend.app.models import User
from backend.app.models.enums import UserRole
from backend.app.security import hash_password
from backend.app.seed_demo import seed_demo_orders


def main():
    scratch = f"officestock_frontend_test_{uuid4().hex}"
    admin_engine = create_database_engine(Settings())
    with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {scratch}")
    engine = create_database_engine(Settings(postgres_db=scratch))
    password = secrets.token_urlsafe(24)
    env = dict(os.environ, POSTGRES_DB=scratch, AUTH_JWT_SECRET=secrets.token_urlsafe(48),
               OFFICESTOCK_E2E_PASSWORD=password)
    env.pop("PGOPTIONS", None)
    env.pop("NO_COLOR", None)
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
            cwd=ROOT, env=env, check=True,
        )
        with Session(engine) as db, db.begin():
            for username, name, role in (
                ("ui-admin", "Алексей Смирнов", UserRole.ADMIN),
                ("ui-manager", "Анна Орлова", UserRole.MANAGER),
                ("ui-keeper", "Иван Зотов", UserRole.WAREHOUSE_KEEPER),
            ):
                db.add(User(username=username, full_name=name, role=role, password_hash=hash_password(password)))
            db.flush()
            seed_demo_orders(db, "ui-admin")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        api_url = f"http://127.0.0.1:{port}"
        env["OFFICESTOCK_API_TARGET"] = api_url
        env["VITE_API_BASE_URL"] = "/api"
        api = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.app.main:create_app", "--factory",
             "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env,
        )
        try:
            with httpx.Client(base_url=api_url, trust_env=False, timeout=3) as client:
                for _ in range(60):
                    if api.poll() is not None:
                        raise RuntimeError("FastAPI завершился до запуска")
                    try:
                        if client.get("/api/health/db").status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.2)
                else:
                    raise RuntimeError("FastAPI не подтвердил готовность БД")
            subprocess.run(
                ["node", "node_modules/@playwright/test/cli.js", "test", *sys.argv[1:]],
                cwd=ROOT / "frontend", env=env, check=True,
            )
        finally:
            api.terminate()
            api.wait(timeout=10)
    finally:
        engine.dispose()
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(f"DROP DATABASE {scratch}")
        admin_engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
