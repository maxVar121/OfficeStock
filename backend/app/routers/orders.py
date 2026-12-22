from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import OrderStatusHistory, SalesOrder, SalesOrderItem, User
from ..models.enums import OrderStatus
from ..permissions import Permission
from ..schemas.orders import (
    OrderCancel, OrderCreate, OrderFilters, OrderHistoryRead, OrderItemAdd, OrderItemRead,
    OrderItemUpdate, OrderListRow, OrderRead, OrderUpdate,
)
from ..services import orders
from ..services.directory import commit


router = APIRouter(prefix="/orders", tags=["Оптовые заказы"])
RecordId = Annotated[int, Path(gt=0, le=2147483647)]
can_manage = Depends(require_permission(Permission.ORDERS_MANAGE))
OrderReader = Annotated[User, Depends(require_permission(Permission.ORDERS_READ))]
OrderManager = Annotated[User, can_manage]
OrderOperator = Annotated[User, Depends(require_permission(Permission.ORDERS_FULFILL))]


@router.get("", response_model=list[OrderListRow], summary="Список заказов")
def list_orders(db: Database, filters: Annotated[OrderFilters, Query()], reader: OrderReader):
    return orders.list_order_rows(db, filters, reader.role)


@router.get("/{id}", response_model=OrderRead, summary="Карточка заказа")
def get_order(id: RecordId, db: Database, reader: OrderReader) -> SalesOrder:
    return orders.get_order(db, id, viewer=reader.role)


@router.post("", response_model=OrderRead, status_code=201, summary="Создать черновик заказа")
def create_order(data: OrderCreate, db: Database, manager: OrderManager) -> SalesOrder:
    order = orders.create_order(db, data, manager.id)
    commit(db, duplicate=orders.DUPLICATE, reference=(404, orders.MISSING_REFERENCE))
    return order


@router.patch("/{id}", response_model=OrderRead, dependencies=[can_manage], summary="Изменить черновик")
def update_order(id: RecordId, data: OrderUpdate, db: Database) -> SalesOrder:
    order = orders.update_order(db, id, data)
    commit(db, reference=(404, orders.MISSING_REFERENCE))
    return order


@router.post("/{id}/items", response_model=OrderItemRead, status_code=201, dependencies=[can_manage], summary="Добавить позицию")
def add_item(id: RecordId, data: OrderItemAdd, db: Database) -> SalesOrderItem:
    item = orders.add_item(db, id, data)
    commit(db, duplicate=orders.DUPLICATE, reference=(404, orders.MISSING_REFERENCE))
    return item


@router.patch("/{id}/items/{item_id}", response_model=OrderItemRead, dependencies=[can_manage], summary="Изменить количество")
def update_item(id: RecordId, item_id: RecordId, data: OrderItemUpdate, db: Database) -> SalesOrderItem:
    item = orders.update_item(db, id, item_id, data.quantity)
    commit(db)
    return item


@router.delete("/{id}/items/{item_id}", status_code=204, dependencies=[can_manage], summary="Удалить позицию черновика")
def delete_item(id: RecordId, item_id: RecordId, db: Database) -> None:
    orders.delete_item(db, id, item_id)
    commit(db)


def _transition(db: Database, identifier: int, target: OrderStatus, actor: User, reason: str | None = None) -> SalesOrder:
    order = orders.transition_order(db, identifier, target, actor.id, reason=reason)
    commit(db)
    return order


@router.post("/{id}/confirm", response_model=OrderRead, summary="Подтвердить заказ и зарезервировать товары")
def confirm(id: RecordId, db: Database, manager: OrderManager) -> SalesOrder:
    return _transition(db, id, OrderStatus.CONFIRMED, manager)


@router.post("/{id}/start-picking", response_model=OrderRead, summary="Начать комплектование")
def start_picking(id: RecordId, db: Database, operator: OrderOperator) -> SalesOrder:
    return _transition(db, id, OrderStatus.PICKING, operator)


@router.post("/{id}/complete-picking", response_model=OrderRead, summary="Завершить комплектование")
def complete_picking(id: RecordId, db: Database, operator: OrderOperator) -> SalesOrder:
    return _transition(db, id, OrderStatus.READY_TO_SHIP, operator)


@router.post("/{id}/ship", response_model=OrderRead, summary="Отгрузить заказ полностью")
def ship(id: RecordId, db: Database, operator: OrderOperator) -> SalesOrder:
    return _transition(db, id, OrderStatus.SHIPPED, operator)


@router.post("/{id}/cancel", response_model=OrderRead, summary="Отменить заказ")
def cancel(id: RecordId, data: OrderCancel, db: Database, manager: OrderManager) -> SalesOrder:
    return _transition(db, id, OrderStatus.CANCELLED, manager, data.reason)


@router.get("/{id}/history", response_model=list[OrderHistoryRead], dependencies=[can_manage], summary="История статусов")
def history(id: RecordId, db: Database) -> list[OrderStatusHistory]:
    return orders.history(db, id)
