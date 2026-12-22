from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError


class HealthStatus(BaseModel):
    status: Literal["ok", "unavailable"]


router = APIRouter(tags=["Диагностика"])


@router.get("/health", summary="Проверка API")
def api_health() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get(
    "/health/db",
    summary="Проверка PostgreSQL",
    responses={503: {"model": HealthStatus, "description": "PostgreSQL недоступен"}},
)
def database_health(request: Request, response: Response) -> HealthStatus:
    engine: Engine = request.app.state.database_engine
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthStatus(status="unavailable")

    return HealthStatus(status="ok")
