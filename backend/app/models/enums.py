from enum import StrEnum

from sqlalchemy import Enum


class UserRole(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    WAREHOUSE_KEEPER = "warehouse_keeper"


class OrderStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    PICKING = "picking"
    READY_TO_SHIP = "ready_to_ship"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


class ReceiptStatus(StrEnum):
    DRAFT = "draft"
    POSTED = "posted"
    CANCELLED = "cancelled"


class MovementType(StrEnum):
    RECEIPT = "receipt"
    SHIPMENT = "shipment"
    RESERVE = "reserve"
    RELEASE = "release"
    WRITE_OFF = "write_off"
    ADJUSTMENT = "adjustment"


def checked_enum(enum_class: type[StrEnum], name: str) -> Enum:
    return Enum(
        enum_class,
        name=name,
        values_callable=lambda members: [member.value for member in members],
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
    )
