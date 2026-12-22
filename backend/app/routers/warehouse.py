from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import StockMovement, User
from ..permissions import Permission
from ..schemas.catalog import Identifier
from ..schemas.warehouse import (
    AdjustmentRequest, MovementFilters, MovementRead, StockFilters, StockRead, WriteOffRequest,
)
from ..services import inventory
from ..services.directory import commit


router = APIRouter(prefix="/warehouse", tags=["Склад"])
can_read = Depends(require_permission(Permission.STOCK_READ))
can_read_history = Depends(require_permission(Permission.STOCK_HISTORY_READ))
Operator = Annotated[User, Depends(require_permission(Permission.STOCK_OPERATE))]
ProductId = Annotated[int, Path(gt=0, le=2147483647)]


@router.get("/stocks", dependencies=[can_read], summary="Складские остатки")
def stocks(db: Database, filters: Annotated[StockFilters, Query()]) -> list[StockRead]:
    return inventory.list_stocks(db, filters)


@router.get("/stocks/{product_id}", dependencies=[can_read], summary="Остаток конкретного товара")
def get_stock(db: Database, product_id: ProductId, warehouse_id: Identifier | None = None) -> StockRead:
    return inventory.get_stock(db, product_id, warehouse_id)


@router.get("/low-stock", dependencies=[can_read], summary="Товары с низким доступным остатком")
def low_stock(db: Database, filters: Annotated[StockFilters, Query()]) -> list[StockRead]:
    return inventory.list_stocks(db, filters, only_low=True)


@router.get("/movements", response_model=list[MovementRead], dependencies=[can_read_history], summary="Журнал движений")
def movements(db: Database, filters: Annotated[MovementFilters, Query()]) -> list[StockMovement]:
    return inventory.list_movements(db, filters)


@router.post("/write-offs", response_model=MovementRead, status_code=201, summary="Списать товар")
def write_off(db: Database, data: WriteOffRequest, operator: Operator) -> StockMovement:
    warehouse = inventory.resolve_warehouse(db, data.warehouse_id)
    movement = inventory.write_off(db, warehouse.id, data.product_id, data.quantity, data.reason, operator.id)
    commit(db)
    return movement


@router.post("/adjustments", response_model=MovementRead, status_code=201, summary="Скорректировать фактический остаток")
def adjust(db: Database, data: AdjustmentRequest, operator: Operator) -> StockMovement:
    warehouse = inventory.resolve_warehouse(db, data.warehouse_id)
    movement = inventory.adjust(db, warehouse.id, data.product_id, data.quantity_on_hand, data.reason, operator.id)
    commit(db)
    return movement
