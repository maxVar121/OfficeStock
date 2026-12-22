from decimal import Decimal
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


def label(length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=length)


CategoryName = Annotated[str, label(120)]
ItemName = Annotated[str, label(200)]
Sku = Annotated[str, label(64)]
ShortText = Annotated[str, label(120)]
Description = Annotated[str, label(4000)]
Identifier = Annotated[int, Field(gt=0, le=2147483647)]
BodyIdentifier = Annotated[int, Field(strict=True, gt=0, le=2147483647)]
Price = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False)]
StockMinimum = Annotated[int, Field(strict=True, ge=0, le=2147483647)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Patch(InputModel):
    non_nullable: ClassVar[frozenset[str]]

    @model_validator(mode="before")
    @classmethod
    def check_fields(cls, data):
        if isinstance(data, dict):
            if not data:
                raise ValueError("Укажите хотя бы одно изменение")
            if any(key in data and data[key] is None for key in cls.non_nullable):
                raise ValueError("Обязательные поля не могут быть null")
        return data


class Page(InputModel):
    offset: int = Field(default=0, ge=0, le=2147483647)
    limit: int = Field(default=100, ge=1, le=200)


class SearchPage(Page):
    q: ItemName | None = None


class ProductFilters(SearchPage):
    category_id: Identifier | None = None
    min_price: Price | None = None
    max_price: Price | None = None
    is_active: bool | None = None
    include_availability: bool = False
    sort_by: Literal["name", "price"] = "name"
    sort_order: Literal["asc", "desc"] = "asc"

    @model_validator(mode="after")
    def check_price_range(self):
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("min_price не может превышать max_price")
        return self


class CategoryCreate(InputModel):
    name: CategoryName
    description: Description | None = None


class CategoryUpdate(Patch):
    non_nullable = frozenset({"name"})
    name: CategoryName | None = None
    description: Description | None = None


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None


class CategoryListRow(CategoryRead):
    product_count: int


class ProductDetails(InputModel):
    description: Description | None = None
    material: ShortText | None = None
    color: Annotated[str, label(80)] | None = None
    dimensions: ShortText | None = None


class ProductCreate(ProductDetails):
    sku: Sku
    name: ItemName
    category_id: BodyIdentifier
    wholesale_price: Price
    min_stock: StockMinimum = 0


class ProductUpdate(Patch, ProductDetails):
    non_nullable = frozenset({"sku", "name", "category_id", "wholesale_price", "min_stock"})
    sku: Sku | None = None
    name: ItemName | None = None
    category_id: BodyIdentifier | None = None
    wholesale_price: Price | None = None
    min_stock: StockMinimum | None = None


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    category_id: int
    description: str | None
    material: str | None
    color: str | None
    dimensions: str | None
    wholesale_price: Decimal
    min_stock: int
    is_active: bool


class ProductListRow(ProductRead):
    quantity_available: int | None = None
