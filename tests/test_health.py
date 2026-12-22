import asyncio
import os
import socket

import httpx
import pytest

from backend.app.main import create_app


def get_health(path: str) -> httpx.Response:
    async def request() -> httpx.Response:
        app = create_app()
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                return await client.get(path)

    return asyncio.run(request())


@pytest.fixture
def unavailable_postgres(monkeypatch):
    with socket.socket() as socket_without_listener:
        socket_without_listener.bind(("127.0.0.1", 0))
        monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
        monkeypatch.setenv("POSTGRES_PORT", str(socket_without_listener.getsockname()[1]))
        monkeypatch.setenv("POSTGRES_DB", "officestock_test")
        monkeypatch.setenv("POSTGRES_USER", "officestock_test")
        monkeypatch.setenv("POSTGRES_PASSWORD", "unused-test-value")
        yield


def test_health_responds_without_database(unavailable_postgres):
    response = get_health("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_database_health_returns_503_when_postgres_is_unreachable(unavailable_postgres):
    response = get_health("/api/health/db")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


@pytest.mark.skipif(
    os.getenv("OFFICESTOCK_TEST_POSTGRES") != "1",
    reason="Укажите OFFICESTOCK_TEST_POSTGRES=1 для проверки с PostgreSQL",
)
def test_database_health_returns_200_with_postgres():
    response = get_health("/api/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
