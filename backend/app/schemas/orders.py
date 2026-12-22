from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

from ..models.enums import OrderStatus
from .catalog import BodyIdentifier, Description, Identifier, InputModel, Patch, Sku, label
from .warehouse import Period, Quantity


class OrderItemAdd(InputModel):
    product_id: BodyIdentifier
    quantity: Quantity


class OrderItemUpdate(InputModel):
    quantity: Quantity


def unique_products(items: list[OrderItemAdd]) -> list[OrderItemAdd]:
    if len({item.product_id for item in items}) != len(items):
        raise ValueError("Товар не может повторяться в одном заказе")
    return items


class OrderCreate(InputModel):
    customer_id: BodyIdentifier
    warehouse_id: BodyIdentifier | None = None
    comment: Description | None = None
    items: Annotated[list[OrderItemAdd], AfterValidator(unique_products)] = Field(default_factory=list)


class OrderUpdate(Patch):
    non_nullable = frozenset({"customer_id", "warehouse_id"})

    customer_id: BodyIdentifier | None = None
    warehouse_id: BodyIdentifier | None = None
    comment: Description | None = None


class OrderCancel(InputModel):
    reason: Annotated[str, label(4000)]


class CustomerOrderFilters(Period):
    status: OrderStatus | None = None
    sort_by: Literal["created_at", "total_amount"] = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"


class OrderFilters(CustomerOrderFilters):
    q: Sku | None = None
    customer_id: Identifier | None = None


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    customer_id: int
    warehouse_id: int
    created_by: int
    created_at: AwareDatetime
    updated_at: AwareDatetime
    confirmed_at: AwareDatetime | None
    shipped_at: AwareDatetime | None
    status: OrderStatus
    total_amount: Decimal
    comment: str | None


class OrderRead(OrderSummary):
    items: list[OrderItemRead]


class OrderListRow(OrderSummary):
    customer_name: str
    item_count: int


class OrderHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    previous_status: OrderStatus
    new_status: OrderStatus
    changed_by: int
    changed_at: AwareDatetime
    comment: str | None
