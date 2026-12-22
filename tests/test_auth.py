import asyncio
import os
import time

import httpx
import jwt
import pytest
from argon2 import PasswordHasher
from sqlalchemy import text

from backend.app.create_user import main as create_accounts
from backend.app.main import create_app


pytestmark = pytest.mark.skipif(
    os.getenv("OFFICESTOCK_TEST_POSTGRES") != "1", reason="Для тестов API нужен PostgreSQL"
)
TEST_SECRET = "test-signing-key-only-not-for-any-deployment"
PASSWORD = "fixture-password-for-auth"
NEW_PASSWORD = "new-fixture-password-for-auth"


@pytest.fixture
def api(postgres_schema, monkeypatch):
    with postgres_schema() as (engine, schema):
        monkeypatch.setenv("PGOPTIONS", f"-c search_path={schema}")
        monkeypatch.setenv("AUTH_JWT_SECRET", TEST_SECRET)
        password_hash = PasswordHasher().hash(PASSWORD)
        with engine.begin() as connection:
            connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
            rows = connection.execute(
                text("INSERT INTO users (username, full_name, password_hash, role, is_active) "
                     "VALUES ('admin-test', 'Администратор', :hash, 'admin', true), "
                     "('manager-test', 'Менеджер', :hash, 'manager', true), "
                     "('worker-test', 'Кладовщик', :hash, 'warehouse_keeper', true), "
                     "('blocked-test', 'Заблокирован', :hash, 'manager', false) "
                     "RETURNING username, id"),
                {"hash": password_hash},
            )
            ids = {username: user_id for username, user_id in rows}

        def call(method, path, *, token=None, **options):
            async def request():
                app = create_app()
                headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
                async with app.router.lifespan_context(app):
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
                    ) as client:
                        return await client.request(method, f"/api{path}", headers=headers, **options)

            return asyncio.run(request())

        yield call, ids, engine, schema


def login(call, username="admin-test", password=PASSWORD):
    return call("POST", "/auth/login", json={"username": username, "password": password})


def token_for(call, username="admin-test", password=PASSWORD):
    response = login(call, username, password)
    assert response.status_code == 200
    return response.json()["access_token"]


def user_data(username="new-test", role="manager"):
    return {"username": username, "full_name": "Новый сотрудник", "role": role, "password": PASSWORD}


def test_login_issues_bearer_token(api):
    call, *_ = api
    response = login(call)
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(("username", "password"), [
    ("admin-test", "wrong-password"),
    ("unknown-test", PASSWORD),
    ("blocked-test", PASSWORD),
])
def test_bad_credentials_are_rejected_without_disclosing_account_state(api, username, password):
    call, *_ = api
    response = login(call, username, password)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"detail": "Неверные учётные данные или токен"}


def test_me_returns_current_user_without_secrets(api):
    call, ids, *_ = api
    response = call("GET", "/auth/me", token=token_for(call, "worker-test"))
    assert response.status_code == 200
    profile = response.json()
    assert set(profile) == {"id", "username", "full_name", "role", "is_active", "created_at"}
    assert profile["id"] == ids["worker-test"]
    assert profile["role"] == "warehouse_keeper"


@pytest.mark.parametrize("token", [None, "invalid-jwt"])
def test_protected_endpoint_rejects_missing_or_invalid_token(api, token):
    call, *_ = api
    response = call("GET", "/auth/me", token=token)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_signed_expired_token_is_rejected(api):
    call, *_ = api
    token = token_for(call)
    claims = jwt.decode(token, options={"verify_signature": False})
    expires_at = int(time.time()) - 1
    expired = jwt.encode(
        {**claims, "iat": expires_at - 60, "exp": expires_at}, TEST_SECRET, algorithm="HS256"
    )
    assert call("GET", "/auth/me", token=expired).status_code == 401


def test_admin_creates_user_with_argon2id(api):
    call, _, engine, schema = api
    token = token_for(call)
    response = call("POST", "/users", token=token, json=user_data())
    assert response.status_code == 201
    profile = response.json()
    assert not {"password", "password_hash"} & profile.keys()
    with engine.begin() as connection:
        connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        saved_hash = connection.execute(
            text("SELECT password_hash FROM users WHERE id = :id"), {"id": profile["id"]}
        ).scalar_one()
    assert saved_hash.startswith("$argon2id$")
    assert PasswordHasher().verify(saved_hash, PASSWORD)
    assert login(call, "new-test").status_code == 200


@pytest.mark.parametrize("username", ["manager-test", "worker-test"])
def test_employee_cannot_manage_users(api, username):
    call, *_ = api
    token = token_for(call, username)
    assert call("GET", "/users", token=token).status_code == 403
    assert call("POST", "/users", token=token, json=user_data()).status_code == 403


def test_duplicate_login_returns_conflict(api):
    call, *_ = api
    response = call("POST", "/users", token=token_for(call), json=user_data("manager-test"))
    assert response.status_code == 409


def test_invalid_role_is_rejected_without_echoing_password(api):
    call, *_ = api
    token = token_for(call)
    response = call("POST", "/users", token=token, json=user_data(role="warehouse_worker"))
    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_validation_never_echoes_submitted_password(api):
    call, *_ = api
    submitted = "secret123"
    response = login(call, "admin-test", submitted + "x" * 250)
    assert response.status_code == 422
    assert submitted not in response.text


def test_admin_lists_and_reads_users(api):
    call, ids, *_ = api
    token = token_for(call)
    response = call("GET", "/users", token=token)
    assert response.status_code == 200
    assert {profile["id"] for profile in response.json()} == set(ids.values())
    assert call("GET", f"/users/{ids['manager-test']}", token=token).json()["username"] == "manager-test"
    assert call("GET", "/users/999999", token=token).status_code == 404


def test_role_change_applies_to_existing_token(api):
    call, ids, *_ = api
    admin = token_for(call)
    manager = token_for(call, "manager-test")
    response = call(
        "PATCH", f"/users/{ids['manager-test']}", token=admin,
        json={"role": "admin", "full_name": "Новое имя"},
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "Новое имя"
    assert call("GET", "/users", token=manager).status_code == 200


def test_blocking_revokes_existing_token_even_after_unblock(api):
    call, ids, *_ = api
    admin = token_for(call)
    manager = token_for(call, "manager-test")
    path = f"/users/{ids['manager-test']}/status"
    response = call("PATCH", path, token=admin, json={"is_active": False})
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert login(call, "manager-test").status_code == 401
    assert call("GET", "/auth/me", token=manager).status_code == 401
    assert call("PATCH", path, token=admin, json={"is_active": True}).status_code == 200
    assert call("GET", "/auth/me", token=manager).status_code == 401
    assert login(call, "manager-test").status_code == 200


@pytest.mark.parametrize(("suffix", "data"), [("/status", {"is_active": False}), ("", {"role": "manager"})])
def test_cannot_remove_last_active_administrator(api, suffix, data):
    call, ids, *_ = api
    response = call("PATCH", f"/users/{ids['admin-test']}{suffix}", token=token_for(call), json=data)
    assert response.status_code == 409


def test_password_change_invalidates_old_password_and_all_sessions(api):
    call, *_ = api
    first = token_for(call)
    second = token_for(call)
    response = call(
        "POST", "/auth/change-password", token=first,
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 204
    assert login(call).status_code == 401
    assert login(call, password=NEW_PASSWORD).status_code == 200
    assert call("GET", "/auth/me", token=first).status_code == 401
    assert call("GET", "/auth/me", token=second).status_code == 401


def test_logout_revokes_only_the_current_session(api):
    call, *_ = api
    first = token_for(call)
    second = token_for(call)
    assert call("POST", "/auth/logout", token=first).status_code == 204
    assert call("GET", "/auth/me", token=first).status_code == 401
    assert call("GET", "/auth/me", token=second).status_code == 200


def test_bootstrap_demo_leaves_existing_password_intact(api, monkeypatch):
    call, *_ = api
    monkeypatch.setattr("getpass.getpass", lambda _prompt: PASSWORD)
    create_accounts(["--demo"])
    create_accounts(["--demo"])
    assert login(call, "demo-admin").status_code == 200
    assert login(call, "demo-manager").status_code == 200
    assert login(call, "demo-warehouse").status_code == 200

    token = token_for(call, "demo-admin")
    response = call("POST", "/auth/change-password", token=token, json={
        "current_password": PASSWORD, "new_password": NEW_PASSWORD,
    })
    assert response.status_code == 204
    create_accounts(["--demo"])
    assert login(call, "demo-admin", NEW_PASSWORD).status_code == 200
    assert login(call, "demo-admin", PASSWORD).status_code == 401
