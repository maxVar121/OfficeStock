from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, computed_field

from ..models.enums import ReceiptStatus
from .catalog import BodyIdentifier, Description, Identifier, InputModel, Patch, Price, Sku
from .warehouse import Period, Quantity


class ReceiptItemInput(InputModel):
    product_id: BodyIdentifier
    quantity: Quantity
    purchase_price: Price


def unique_products(items: list[ReceiptItemInput]) -> list[ReceiptItemInput]:
    if len({item.product_id for item in items}) != len(items):
        raise ValueError("Товар не может повторяться в одном поступлении")
    return items


Items = Annotated[list[ReceiptItemInput], AfterValidator(unique_products)]


class ReceiptCreate(InputModel):
    receipt_number: Sku
    supplier_id: BodyIdentifier
    warehouse_id: BodyIdentifier | None = None
    comment: Description | None = None
    items: Items = Field(default_factory=list)


class ReceiptUpdate(Patch):
    non_nullable = frozenset({"receipt_number", "supplier_id", "warehouse_id", "items"})

    receipt_number: Sku | None = None
    supplier_id: BodyIdentifier | None = None
    warehouse_id: BodyIdentifier | None = None
    comment: Description | None = None
    items: Items | None = None


class ReceiptFilters(Period):
    q: Sku | None = None
    supplier_id: Identifier | None = None
    status: ReceiptStatus | None = None


class ReceiptItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity: int
    purchase_price: Decimal


class ReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_number: str
    supplier_id: int
    warehouse_id: int
    created_by: int
    created_at: AwareDatetime
    posted_by: int | None
    posted_at: AwareDatetime | None
    status: ReceiptStatus
    comment: str | None
    items: list[ReceiptItemRead]

    @computed_field
    @property
    def total_amount(self) -> Decimal:
        return sum((item.purchase_price * item.quantity for item in self.items), Decimal("0.00"))
