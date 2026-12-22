from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import Supplier
from ..permissions import Permission
from ..schemas.catalog import SearchPage
from ..schemas.partners import SupplierCreate, SupplierRead, SupplierUpdate
from ..services import partners


router = APIRouter(prefix="/suppliers", tags=["Поставщики"])
RecordId = Annotated[int, Path(gt=0, le=2147483647)]
can_read = Depends(require_permission(Permission.SUPPLIERS_READ))
can_write = Depends(require_permission(Permission.SUPPLIERS_MANAGE))


@router.get("", response_model=list[SupplierRead], dependencies=[can_read])
def list_suppliers(db: Database, filters: Annotated[SearchPage, Query()]) -> list[Supplier]:
    return partners.list_suppliers(db, filters)


@router.get("/{id}", response_model=SupplierRead, dependencies=[can_read])
def get_supplier(id: RecordId, db: Database) -> Supplier:
    return partners.get_supplier(db, id)


@router.post("", response_model=SupplierRead, status_code=201, dependencies=[can_write])
def create_supplier(data: SupplierCreate, db: Database) -> Supplier:
    return partners.create_supplier(db, data)


@router.patch("/{id}", response_model=SupplierRead, dependencies=[can_write])
def update_supplier(id: RecordId, data: SupplierUpdate, db: Database) -> Supplier:
    return partners.update_supplier(db, id, data)


@router.delete("/{id}", status_code=204, dependencies=[can_write])
def delete_supplier(id: RecordId, db: Database) -> None:
    partners.delete_supplier(db, id)
