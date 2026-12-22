import argparse
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import Settings
from .database import create_database_engine
from .models import Category, Customer, GoodsReceipt, Product, SalesOrder, Supplier, User, Warehouse
from .models.enums import OrderStatus
from .permissions import ROLE_PERMISSIONS, Permission
from .schemas.orders import OrderCreate, OrderItemAdd
from .schemas.receipts import ReceiptCreate, ReceiptItemInput
from .services import orders, receipts
from .services.directory import DirectoryError


DEMO_CATEGORIES = (
    "Офисные столы", "Офисные кресла", "Офисные стулья", "Шкафы",
    "Тумбы", "Переговорные столы", "Мебель для персонала", "Комплектующие",
)

DEMO_PRODUCTS = (
    ("DEMO-DESK-01", "Стол офисный 1400", "Офисные столы", "8750.00"),
    ("DEMO-CHAIR-01", "Кресло офисное с сетчатой спинкой", "Офисные кресла", "11490.00"),
    ("DEMO-CABINET-01", "Шкаф для документов", "Шкафы", "15990.00"),
    ("DEMO-PEDESTAL-01", "Тумба мобильная", "Тумбы", "5490.00"),
    ("DEMO-DESK-02", "Стол офисный 1200, белый", "Офисные столы", "7490.00"),
    ("DEMO-DESK-03", "Стол угловой 1600", "Офисные столы", "13900.00"),
    ("DEMO-DESK-04", "Стол с регулировкой высоты", "Офисные столы", "32900.00"),
    ("DEMO-CHAIR-02", "Кресло руководителя", "Офисные кресла", "21900.00"),
    ("DEMO-CHAIR-03", "Кресло компактное серое", "Офисные кресла", "8490.00"),
    ("DEMO-CHAIR-04", "Кресло с поясничной поддержкой", "Офисные кресла", "17650.00"),
    ("DEMO-VISITOR-01", "Стул посетителя, ткань", "Офисные стулья", "3490.00"),
    ("DEMO-VISITOR-02", "Стул штабелируемый", "Офисные стулья", "4150.00"),
    ("DEMO-VISITOR-03", "Стул на полозьях", "Офисные стулья", "5790.00"),
    ("DEMO-CABINET-02", "Шкаф архивный металлический", "Шкафы", "23850.00"),
    ("DEMO-CABINET-03", "Шкаф гардеробный двухсекционный", "Шкафы", "19600.00"),
    ("DEMO-PEDESTAL-02", "Тумба с замком, три ящика", "Тумбы", "6850.00"),
    ("DEMO-PEDESTAL-03", "Тумба приставная с полкой", "Тумбы", "7900.00"),
    ("DEMO-MEETING-01", "Стол переговорный на 6 мест", "Переговорные столы", "24900.00"),
    ("DEMO-MEETING-02", "Стол переговорный овальный", "Переговорные столы", "39900.00"),
    ("DEMO-STAFF-01", "Рабочая станция на 2 места", "Мебель для персонала", "24800.00"),
    ("DEMO-STAFF-02", "Секция ресепшена", "Мебель для персонала", "31500.00"),
    ("DEMO-STAFF-03", "Стеллаж открытый, 5 полок", "Мебель для персонала", "10290.00"),
    ("DEMO-PART-01", "Кабельный лоток под стол", "Комплектующие", "1290.00"),
    ("DEMO-PART-02", "Экран настольный акустический", "Комплектующие", "4490.00"),
)

DEMO_PRODUCT_DETAILS = {
    "DEMO-DESK-01": {"material": "ЛДСП", "color": "Дуб", "dimensions": "1400 × 700 × 750 мм"},
    "DEMO-DESK-02": {"material": "ЛДСП", "color": "Белый", "dimensions": "1200 × 600 × 750 мм"},
    "DEMO-CHAIR-01": {"material": "Сетка, пластик", "color": "Чёрный"},
    "DEMO-VISITOR-01": {"material": "Сталь, ткань", "color": "Синий"},
    "DEMO-CABINET-01": {"min_stock": 3},
    "DEMO-CABINET-02": {"material": "Сталь", "color": "Серый", "dimensions": "900 × 450 × 1850 мм"},
    "DEMO-PEDESTAL-03": {"material": "ЛДСП", "color": "Орех"},
    "DEMO-MEETING-01": {"material": "ЛДСП, сталь", "dimensions": "1800 × 900 × 750 мм"},
    "DEMO-STAFF-01": {"material": "ЛДСП, сталь", "dimensions": "1400 × 1400 × 750 мм"},
    "DEMO-PART-01": {"material": "Сталь", "color": "Чёрный", "dimensions": "600 × 120 × 80 мм"},
}


def seed_demo(session: Session) -> None:
    """Добавляет демонстрационные справочники в транзакции вызывающего кода."""
    # Уникальные ключи PostgreSQL защищают и от повторных запусков, и от гонок.
    session.execute(
        insert(Category).values([{"name": name} for name in DEMO_CATEGORIES])
        .on_conflict_do_nothing(index_elements=[Category.name])
    )
    categories = session.execute(
        select(Category.name, Category.id).where(Category.name.in_(DEMO_CATEGORIES))
    )
    category_ids = {name: identifier for name, identifier in categories}
    products = [
        {
            "sku": sku,
            "name": name,
            "category_id": category_ids[category],
            "wholesale_price": Decimal(price),
            "material": None,
            "color": None,
            "dimensions": None,
            "min_stock": 0,
            **DEMO_PRODUCT_DETAILS.get(sku, {}),
        }
        for sku, name, category, price in DEMO_PRODUCTS
    ]
    session.execute(insert(Product).values(products).on_conflict_do_nothing(index_elements=[Product.sku]))
    session.execute(
        insert(Warehouse).values(code="MAIN", name="Основной склад")
        .on_conflict_do_nothing(index_elements=[Warehouse.code])
    )
    session.execute(
        insert(Supplier).values([
            {"name": "Демо-поставщик «Офисная мебель»", "email": "furniture@example.com"},
            {"name": "Демо-поставщик «Мебельные решения»", "email": "supply@example.com"},
            {"name": "Демо-поставщик «Линия офиса»", "email": "line@example.com"},
            {"name": "Демо-поставщик «Склад Модуль»", "email": "module@example.com"},
        ]).on_conflict_do_nothing(index_elements=[Supplier.name])
    )
    session.execute(
        insert(Customer).values([
            {"company_name": "Демо-клиент «Вектор»", "inn": "0000000001", "email": "vector@example.com"},
            {"company_name": "Демо-клиент «Север»", "inn": "0000000002", "email": "sever@example.com"},
            {"company_name": "Демо-клиент «Горизонт»", "inn": "0000001011", "email": "horizon@example.com"},
            {"company_name": "Демо-клиент «Орбита»", "inn": "0000001029", "email": "orbita@example.com"},
            {"company_name": "Демо-клиент «Квартал»", "inn": "0000001036", "email": "quarter@example.com"},
            {"company_name": "Демо-клиент «Грань»", "inn": "0000001043", "email": "edge@example.com"},
        ]).on_conflict_do_nothing(index_elements=[Customer.inn])
    )


def seed_demo_stock(session: Session, username: str) -> None:
    actor = session.scalar(select(User).where(User.username == username, User.is_active.is_(True)))
    if actor is None or Permission.RECEIPTS_MANAGE not in ROLE_PERMISSIONS[actor.role]:
        raise DirectoryError(403, "Укажите активного администратора или кладовщика")

    # Отдельный ключ сериализует параллельные запуски демонстрационного наполнения.
    session.execute(text("SELECT pg_advisory_xact_lock(53471, 5)"))
    seed_demo(session)
    sample_receipts = (
        ("DEMO-RECEIPT-01", "Демо-поставщик «Офисная мебель»", (
            ("DEMO-DESK-01", 20, "6000.00"),
            ("DEMO-CHAIR-01", 14, "7100.00"),
        )),
        ("DEMO-RECEIPT-02", "Демо-поставщик «Мебельные решения»", (
            ("DEMO-CABINET-01", 2, "9800.00"),
            ("DEMO-PEDESTAL-01", 9, "3500.00"),
        )),
    )
    for number, supplier_name, items in sample_receipts:
        if session.scalar(select(GoodsReceipt.id).where(GoodsReceipt.receipt_number == number)) is not None:
            continue
        supplier_id = session.scalars(select(Supplier.id).where(Supplier.name == supplier_name)).one()
        product_ids = dict(session.execute(
            select(Product.sku, Product.id).where(Product.sku.in_([sku for sku, _, _ in items]))
        ).all())
        draft = receipts.create_receipt(
            session,
            ReceiptCreate(
                receipt_number=number,
                supplier_id=supplier_id,
                comment="Демонстрационное поступление",
                items=[
                    ReceiptItemInput(product_id=product_ids[sku], quantity=quantity, purchase_price=Decimal(price))
                    for sku, quantity, price in items
                ],
            ),
            actor.id,
        )
        session.flush()
        receipts.post_receipt(session, draft.id, actor.id)


def seed_demo_orders(session: Session, username: str) -> None:
    actor = session.scalar(select(User).where(User.username == username, User.is_active.is_(True)))
    required = {Permission.ORDERS_MANAGE, Permission.ORDERS_FULFILL}
    if actor is None or not required.issubset(ROLE_PERMISSIONS[actor.role]):
        raise DirectoryError(403, "Укажите активного администратора для демонстрационных заказов")

    session.execute(text("SELECT pg_advisory_xact_lock(53471, 6)"))
    seed_demo_stock(session, username)
    fulfilment = (OrderStatus.CONFIRMED, OrderStatus.PICKING, OrderStatus.READY_TO_SHIP, OrderStatus.SHIPPED)
    examples = (
        ("0000000001", (("DEMO-DESK-01", 2),), ()),
        ("0000000002", (("DEMO-CHAIR-01", 1),), ()),
        ("0000001011", (("DEMO-DESK-01", 4),), fulfilment[:1]),
        ("0000001029", (("DEMO-CHAIR-01", 3),), fulfilment[:1]),
        ("0000001036", (("DEMO-DESK-01", 2), ("DEMO-CHAIR-01", 1)), fulfilment[:2]),
        ("0000001043", (("DEMO-CHAIR-01", 2),), fulfilment[:3]),
        ("0000000002", (("DEMO-DESK-01", 3),), fulfilment),
        ("0000001011", (("DEMO-CHAIR-01", 2),), fulfilment),
        ("0000001029", (("DEMO-CABINET-01", 1),), (OrderStatus.CONFIRMED, OrderStatus.CANCELLED)),
        ("0000001036", (("DEMO-PEDESTAL-01", 2),), fulfilment),
    )
    for index, (inn, items, steps) in enumerate(examples, start=1):
        number = f"DEMO-ORDER-{index:02d}"
        if session.scalar(select(SalesOrder.id).where(SalesOrder.order_number == number)) is not None:
            continue
        customer_id = session.scalars(select(Customer.id).where(Customer.inn == inn)).one()
        product_ids = dict(session.execute(
            select(Product.sku, Product.id).where(Product.sku.in_([sku for sku, _ in items]))
        ).all())
        draft = orders.create_order(
            session,
            OrderCreate(
                customer_id=customer_id,
                comment="Демонстрационный заказ",
                items=[OrderItemAdd(product_id=product_ids[sku], quantity=quantity) for sku, quantity in items],
            ),
            actor.id,
            custom_number=number,
        )
        for target in steps:
            reason = "Демонстрация отказа клиента" if target == OrderStatus.CANCELLED else None
            orders.transition_order(session, draft.id, target, actor.id, reason=reason)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Заполнить демонстрационные справочники OfficeStock.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--warehouse-actor", help="Логин администратора или кладовщика для проведения демопоступлений")
    modes.add_argument("--orders-actor", help="Логин администратора для создания и проведения демозаказов")
    args = parser.parse_args(argv)
    engine = create_database_engine(Settings())
    try:
        with Session(engine) as session, session.begin():
            if args.orders_actor is not None:
                seed_demo_orders(session, args.orders_actor)
            elif args.warehouse_actor is not None:
                seed_demo_stock(session, args.warehouse_actor)
            else:
                seed_demo(session)
    except DirectoryError as error:
        parser.exit(1, f"{error}\n")
    finally:
        engine.dispose()
    if args.orders_actor is not None:
        print("Демонстрационные справочники, поступления и заказы OfficeStock готовы.")
    elif args.warehouse_actor is not None:
        print("Демонстрационные справочники и поступления OfficeStock готовы.")
    else:
        print("Демонстрационные справочники OfficeStock готовы.")


if __name__ == "__main__":
    main()
