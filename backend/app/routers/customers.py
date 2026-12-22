from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import Customer, SalesOrder
from ..permissions import Permission
from ..schemas.catalog import SearchPage
from ..schemas.orders import CustomerOrderFilters, OrderSummary
from ..schemas.partners import CustomerCreate, CustomerRead, CustomerUpdate
from ..services import orders, partners


router = APIRouter(prefix="/customers", tags=["Клиенты"])
RecordId = Annotated[int, Path(gt=0, le=2147483647)]
can_read = Depends(require_permission(Permission.CUSTOMERS_MANAGE))
can_write = Depends(require_permission(Permission.CUSTOMERS_MANAGE))
can_delete = Depends(require_permission(Permission.CUSTOMERS_DELETE))


@router.get("", response_model=list[CustomerRead], dependencies=[can_read])
def list_customers(db: Database, filters: Annotated[SearchPage, Query()]) -> list[Customer]:
    return partners.list_customers(db, filters)


@router.get("/{id}", response_model=CustomerRead, dependencies=[can_read])
def get_customer(id: RecordId, db: Database) -> Customer:
    return partners.get_customer(db, id)


@router.get("/{id}/orders", response_model=list[OrderSummary], dependencies=[can_read], summary="История заказов клиента")
def list_customer_orders(id: RecordId, db: Database, filters: Annotated[CustomerOrderFilters, Query()]) -> list[SalesOrder]:
    return orders.list_orders(db, filters, customer_id=id)


@router.post("", response_model=CustomerRead, status_code=201, dependencies=[can_write])
def create_customer(data: CustomerCreate, db: Database) -> Customer:
    return partners.create_customer(db, data)


@router.patch("/{id}", response_model=CustomerRead, dependencies=[can_write])
def update_customer(id: RecordId, data: CustomerUpdate, db: Database) -> Customer:
    return partners.update_customer(db, id, data)


@router.delete("/{id}", status_code=204, dependencies=[can_delete])
def delete_customer(id: RecordId, db: Database) -> None:
    partners.delete_customer(db, id)
