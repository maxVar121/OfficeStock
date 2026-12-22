from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..dependencies import Database, require_permission
from ..models import GoodsReceipt, User
from ..permissions import Permission
from ..schemas.receipts import ReceiptCreate, ReceiptFilters, ReceiptRead, ReceiptUpdate
from ..services import receipts
from ..services.directory import commit


router = APIRouter(prefix="/receipts", tags=["Поступления"])
ReceiptId = Annotated[int, Path(gt=0, le=2147483647)]
can_manage = Depends(require_permission(Permission.RECEIPTS_MANAGE))
can_cancel = Depends(require_permission(Permission.RECEIPTS_CANCEL))
Operator = Annotated[User, can_manage]


@router.get("", response_model=list[ReceiptRead], dependencies=[can_manage], summary="Список поступлений")
def list_receipts(db: Database, filters: Annotated[ReceiptFilters, Query()]) -> list[GoodsReceipt]:
    return receipts.list_receipts(db, filters)


@router.get("/{id}", response_model=ReceiptRead, dependencies=[can_manage], summary="Карточка поступления")
def get_receipt(id: ReceiptId, db: Database) -> GoodsReceipt:
    return receipts.get_receipt(db, id)


@router.post("", response_model=ReceiptRead, status_code=201, summary="Создать черновик поступления")
def create_receipt(db: Database, data: ReceiptCreate, operator: Operator) -> GoodsReceipt:
    receipt = receipts.create_receipt(db, data, operator.id)
    commit(db, duplicate=receipts.RECEIPT_DUPLICATE, reference=(404, receipts.RECEIPT_REFS_MISSING))
    return receipt


@router.patch("/{id}", response_model=ReceiptRead, dependencies=[can_manage], summary="Изменить черновик поступления")
def update_receipt(id: ReceiptId, db: Database, data: ReceiptUpdate) -> GoodsReceipt:
    receipt = receipts.update_receipt(db, id, data)
    commit(db, duplicate=receipts.RECEIPT_DUPLICATE, reference=(404, receipts.RECEIPT_REFS_MISSING))
    return receipt


@router.post("/{id}/post", response_model=ReceiptRead, summary="Провести поступление")
def post_receipt(id: ReceiptId, db: Database, operator: Operator) -> GoodsReceipt:
    receipt = receipts.post_receipt(db, id, operator.id)
    commit(db)
    return receipt


@router.post("/{id}/cancel", response_model=ReceiptRead, dependencies=[can_cancel], summary="Отменить черновик")
def cancel_receipt(id: ReceiptId, db: Database) -> GoodsReceipt:
    receipt = receipts.cancel_receipt(db, id)
    commit(db)
    return receipt
