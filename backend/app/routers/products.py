from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import Product
from ..permissions import Permission
from ..schemas.catalog import ProductCreate, ProductFilters, ProductListRow, ProductRead, ProductUpdate
from ..services import catalog


router = APIRouter(prefix="/products", tags=["Товары"])
RecordId = Annotated[int, Path(gt=0, le=2147483647)]
can_read = Depends(require_permission(Permission.CATALOG_READ))
can_write = Depends(require_permission(Permission.CATALOG_MANAGE))


@router.get("", response_model=list[ProductListRow], response_model_exclude_unset=True, dependencies=[can_read])
def list_products(db: Database, filters: Annotated[ProductFilters, Query()]):
    return catalog.list_products(db, filters)


@router.get("/{id}", response_model=ProductRead, dependencies=[can_read])
def get_product(id: RecordId, db: Database) -> Product:
    return catalog.get_product(db, id)


@router.post("", response_model=ProductRead, status_code=201, dependencies=[can_write])
def create_product(data: ProductCreate, db: Database) -> Product:
    return catalog.create_product(db, data)


@router.patch("/{id}", response_model=ProductRead, dependencies=[can_write])
def update_product(id: RecordId, data: ProductUpdate, db: Database) -> Product:
    return catalog.update_product(db, id, data)


@router.patch("/{id}/archive", response_model=ProductRead, dependencies=[can_write])
def archive_product(id: RecordId, db: Database) -> Product:
    return catalog.set_product_active(db, id, False)


@router.patch("/{id}/restore", response_model=ProductRead, dependencies=[can_write])
def restore_product(id: RecordId, db: Database) -> Product:
    return catalog.set_product_active(db, id, True)
