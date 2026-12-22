from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ..models.enums import MovementType
from .catalog import BodyIdentifier, Identifier, InputModel, Page, SearchPage, StockMinimum, label


Quantity = Annotated[int, Field(strict=True, gt=0, le=2147483647)]


class Period(Page):
    date_from: AwareDatetime | None = None
    date_to: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_period(self):
        if self.date_from is not None and self.date_to is not None and self.date_from >= self.date_to:
            raise ValueError("date_to должна быть позже date_from")
        return self


class StockFilters(SearchPage):
    warehouse_id: Identifier | None = None
    category_id: Identifier | None = None
    low_stock: bool | None = None
    out_of_stock: bool | None = None
    sort_by: Literal["quantity_on_hand", "quantity_available"] = "quantity_available"
    sort_order: Literal["asc", "desc"] = "asc"


class StockRead(BaseModel):
    product_id: int
    warehouse_id: int
    sku: str
    name: str
    category_id: int
    min_stock: int
    quantity_on_hand: int
    quantity_reserved: int
    quantity_available: int


class ManualOperation(InputModel):
    product_id: BodyIdentifier
    warehouse_id: BodyIdentifier | None = None
    reason: Annotated[str, label(4000)]


class WriteOffRequest(ManualOperation):
    quantity: Quantity


class AdjustmentRequest(ManualOperation):
    quantity_on_hand: StockMinimum


class MovementFilters(Period):
    warehouse_id: Identifier | None = None
    product_id: Identifier | None = None
    movement_type: MovementType | None = None
    sort_order: Literal["asc", "desc"] = "desc"


class MovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    warehouse_id: int
    movement_type: MovementType
    quantity_delta: int
    reserved_delta: int
    sales_order_id: int | None
    goods_receipt_id: int | None
    performed_by: int | None
    reason: str | None
    created_at: AwareDatetime
