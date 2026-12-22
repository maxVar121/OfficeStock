from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..models import Category, Product, Stock, Warehouse
from ..schemas.catalog import CategoryCreate, CategoryUpdate, Page, ProductCreate, ProductFilters, ProductUpdate
from . import inventory
from .directory import commit, get_record


CATEGORY_MISSING = "Категория не найдена"
CATEGORY_DUPLICATE = "Категория с таким названием уже существует"
PRODUCT_DUPLICATE = "Товар с таким артикулом уже существует"


def list_categories(db: Session, page: Page):
    product_count = select(func.count()).select_from(Product).where(
        Product.category_id == Category.id,
    ).scalar_subquery()
    statement = select(Category.__table__, product_count.label("product_count"))
    return db.execute(statement.order_by(Category.name, Category.id).offset(page.offset).limit(page.limit)).mappings().all()


def get_category(db: Session, identifier: int) -> Category:
    return get_record(db, Category, identifier, CATEGORY_MISSING)


def create_category(db: Session, data: CategoryCreate) -> Category:
    category = Category(**data.model_dump())
    db.add(category)
    commit(db, duplicate=CATEGORY_DUPLICATE)
    return category


def update_category(db: Session, identifier: int, data: CategoryUpdate) -> Category:
    category = get_category(db, identifier)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(category, field, value)
    commit(db, duplicate=CATEGORY_DUPLICATE)
    return category


def delete_category(db: Session, identifier: int) -> None:
    db.delete(get_category(db, identifier))
    commit(db, reference=(409, "Категория используется товарами"))


def list_products(db: Session, filters: ProductFilters):
    statement = select(Product.__table__)
    if filters.include_availability:
        warehouse = select(Warehouse.id).where(Warehouse.code == inventory.MAIN_WAREHOUSE_CODE).scalar_subquery()
        _, _, available = inventory.stock_quantities()
        statement = statement.add_columns(available.label("quantity_available")).outerjoin(
            Stock, and_(Stock.product_id == Product.id, Stock.warehouse_id == warehouse),
        )
    if filters.q:
        statement = statement.where(or_(
            Product.name.icontains(filters.q, autoescape=True),
            Product.sku.icontains(filters.q, autoescape=True),
        ))
    if filters.category_id is not None:
        statement = statement.where(Product.category_id == filters.category_id)
    if filters.min_price is not None:
        statement = statement.where(Product.wholesale_price >= filters.min_price)
    if filters.max_price is not None:
        statement = statement.where(Product.wholesale_price <= filters.max_price)
    if filters.is_active is not None:
        statement = statement.where(Product.is_active.is_(filters.is_active))
    column = Product.name if filters.sort_by == "name" else Product.wholesale_price
    ordering = column.asc() if filters.sort_order == "asc" else column.desc()
    return db.execute(statement.order_by(ordering, Product.id).offset(filters.offset).limit(filters.limit)).mappings().all()


def get_product(db: Session, identifier: int) -> Product:
    return get_record(db, Product, identifier, "Товар не найден")


def create_product(db: Session, data: ProductCreate) -> Product:
    get_category(db, data.category_id)
    product = Product(**data.model_dump())
    db.add(product)
    commit(db, duplicate=PRODUCT_DUPLICATE, reference=(404, CATEGORY_MISSING))
    return product


def update_product(db: Session, identifier: int, data: ProductUpdate) -> Product:
    product = get_product(db, identifier)
    if data.category_id is not None:
        get_category(db, data.category_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    commit(db, duplicate=PRODUCT_DUPLICATE, reference=(404, CATEGORY_MISSING))
    return product


def set_product_active(db: Session, identifier: int, active: bool) -> Product:
    product = get_product(db, identifier)
    product.is_active = active
    commit(db)
    return product
