from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Customer, Supplier
from ..schemas.catalog import SearchPage
from ..schemas.partners import CustomerCreate, CustomerUpdate, SupplierCreate, SupplierUpdate
from .directory import commit, get_record


CUSTOMER_DUPLICATE = "Клиент с таким ИНН уже существует"
SUPPLIER_DUPLICATE = "Поставщик с таким названием уже существует"


def list_customers(db: Session, page: SearchPage) -> list[Customer]:
    statement = select(Customer)
    if page.q:
        statement = statement.where(or_(
            Customer.company_name.icontains(page.q, autoescape=True),
            Customer.inn.icontains(page.q, autoescape=True),
        ))
    return list(db.scalars(statement.order_by(Customer.company_name, Customer.id).offset(page.offset).limit(page.limit)))


def get_customer(db: Session, identifier: int) -> Customer:
    return get_record(db, Customer, identifier, "Клиент не найден")


def create_customer(db: Session, data: CustomerCreate) -> Customer:
    customer = Customer(**data.model_dump())
    db.add(customer)
    commit(db, duplicate=CUSTOMER_DUPLICATE)
    return customer


def update_customer(db: Session, identifier: int, data: CustomerUpdate) -> Customer:
    customer = get_customer(db, identifier)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    commit(db, duplicate=CUSTOMER_DUPLICATE)
    return customer


def delete_customer(db: Session, identifier: int) -> None:
    db.delete(get_customer(db, identifier))
    commit(db, reference=(409, "У клиента есть заказы"))


def list_suppliers(db: Session, page: SearchPage) -> list[Supplier]:
    statement = select(Supplier)
    if page.q:
        statement = statement.where(Supplier.name.icontains(page.q, autoescape=True))
    return list(db.scalars(statement.order_by(Supplier.name, Supplier.id).offset(page.offset).limit(page.limit)))


def get_supplier(db: Session, identifier: int) -> Supplier:
    return get_record(db, Supplier, identifier, "Поставщик не найден")


def create_supplier(db: Session, data: SupplierCreate) -> Supplier:
    supplier = Supplier(**data.model_dump())
    db.add(supplier)
    commit(db, duplicate=SUPPLIER_DUPLICATE)
    return supplier


def update_supplier(db: Session, identifier: int, data: SupplierUpdate) -> Supplier:
    supplier = get_supplier(db, identifier)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(supplier, field, value)
    commit(db, duplicate=SUPPLIER_DUPLICATE)
    return supplier


def delete_supplier(db: Session, identifier: int) -> None:
    db.delete(get_supplier(db, identifier))
    commit(db, reference=(409, "У поставщика есть документы поступления"))
