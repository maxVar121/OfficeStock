from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import Category
from ..permissions import Permission
from ..schemas.catalog import CategoryCreate, CategoryListRow, CategoryRead, CategoryUpdate, Page
from ..services import catalog


router = APIRouter(prefix="/categories", tags=["Категории"])
RecordId = Annotated[int, Path(gt=0, le=2147483647)]
can_read = Depends(require_permission(Permission.CATALOG_READ))
can_write = Depends(require_permission(Permission.CATALOG_MANAGE))


@router.get("", response_model=list[CategoryListRow], dependencies=[can_read])
def list_categories(db: Database, filters: Annotated[Page, Query()]):
    return catalog.list_categories(db, filters)


@router.get("/{id}", response_model=CategoryRead, dependencies=[can_read])
def get_category(id: RecordId, db: Database) -> Category:
    return catalog.get_category(db, id)


@router.post("", response_model=CategoryRead, status_code=201, dependencies=[can_write])
def create_category(data: CategoryCreate, db: Database) -> Category:
    return catalog.create_category(db, data)


@router.patch("/{id}", response_model=CategoryRead, dependencies=[can_write])
def update_category(id: RecordId, data: CategoryUpdate, db: Database) -> Category:
    return catalog.update_category(db, id, data)


@router.delete("/{id}", status_code=204, dependencies=[can_write])
def delete_category(id: RecordId, db: Database) -> None:
    catalog.delete_category(db, id)
