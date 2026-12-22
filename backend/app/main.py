from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import Settings
from .database import create_database_engine
from .http_errors import register_error_handlers
from .routers.auth import router as auth_router
from .routers.categories import router as categories_router
from .routers.customers import router as customers_router
from .routers.health import router as health_router
from .routers.orders import router as orders_router
from .routers.products import router as products_router
from .routers.receipts import router as receipts_router
from .routers.reports import dashboard_router, router as reports_router
from .routers.suppliers import router as suppliers_router
from .routers.users import router as users_router
from .routers.warehouse import router as warehouse_router


def create_app() -> FastAPI:
    """Создаёт API и управляет пулом соединений в течение его работы."""
    settings = Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_database_engine(settings)
        app.state.database_engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="OfficeStock", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    register_error_handlers(app)
    app.include_router(health_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(users_router, prefix="/api")
    app.include_router(categories_router, prefix="/api")
    app.include_router(products_router, prefix="/api")
    app.include_router(customers_router, prefix="/api")
    app.include_router(orders_router, prefix="/api")
    app.include_router(suppliers_router, prefix="/api")
    app.include_router(warehouse_router, prefix="/api")
    app.include_router(receipts_router, prefix="/api")
    app.include_router(dashboard_router, prefix="/api")
    app.include_router(reports_router, prefix="/api")
    return app
