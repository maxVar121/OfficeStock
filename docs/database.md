# База данных OfficeStock

Предметную схему PostgreSQL создаёт ревизия Alembic `0002`. Ревизии `0003`, `0004` и `0005` добавляют серверные сессии, аудит складских движений, а также даты и историю статусов заказов. Первичные ключи предметных таблиц — целочисленные `id`. Внешние ключи защищают связанное содержимое, а удаление учётной записи каскадно удаляет её сессии.

## Таблицы и поля

| Таблица | Назначение и поля помимо `id` |
| --- | --- |
| `users` | Пользователи. `username` — уникальный логин, `password_hash` — хеш пароля, `full_name` — имя, `role` — роль, `is_active` — признак активности, `created_at` — время создания. |
| `auth_sessions` | Серверные сессии. `id` соответствует идентификатору `jti` в JWT, `user_id` ссылается на пользователя, `expires_at` задаёт срок действия. |
| `categories` | Категории мебели. `name` — уникальное название, `description` — описание. |
| `products` | Каталог. `sku` — уникальный артикул, `name` — название, `category_id` — категория, `description` — описание, `dimensions` — габариты, `material` — материал, `color` — цвет, `wholesale_price` — оптовая цена, `min_stock` — минимальный остаток, `is_active` — признак активности. |
| `warehouses` | Склады. `code` — уникальный код, `name` — название, `address` — адрес. |
| `stocks` | Остатки. `warehouse_id` и `product_id` образуют уникальную пару. `quantity_on_hand` — фактический остаток, `quantity_reserved` — резерв. |
| `customers` | Покупатели. `company_name` — название, `inn` — необязательный уникальный ИНН, `contact_person` — контактное лицо, `phone` — телефон, `email` — почта, `address` — адрес, `comment` — примечание. |
| `suppliers` | Поставщики. `name` — уникальное название. Контактные поля — `contact_person`, `phone`, `email`, `address`, `comment`. |
| `sales_orders` | Оптовые заказы. `order_number` — уникальный номер, `customer_id` — покупатель, `warehouse_id` — склад, `created_by` — автор, `status` — статус, `total_amount` — сумма, `comment` — примечание. Даты — `created_at`, `updated_at`, `confirmed_at` и `shipped_at`. |
| `order_status_history` | Переходы статусов. `order_id` — заказ, `previous_status` и `new_status` — статусы, `changed_by` и `changed_at` — автор и время операции, `comment` — комментарий или причина отмены. |
| `sales_order_items` | Позиции заказа. `order_id` — заказ, `product_id` — товар, `quantity` — количество, `unit_price` — цена на момент оформления, `line_total` — вычисляемая стоимость позиции. Пара `order_id` и `product_id` уникальна. |
| `goods_receipts` | Поступления. `receipt_number` — уникальный номер, `supplier_id` — поставщик, `warehouse_id` — склад, `created_by` — автор, `created_at` — дата создания. `posted_by` и `posted_at` содержат автора и дату проведения, `status` — статус, `comment` — комментарий. |
| `goods_receipt_items` | Позиции поступления. `receipt_id` — поступление, `product_id` — товар, `quantity` — количество, `purchase_price` — закупочная цена. Пара `receipt_id` и `product_id` уникальна. |
| `stock_movements` | История. `product_id` и `warehouse_id` определяют товар и склад, `movement_type` — тип операции, `quantity_delta` — изменение факта, `reserved_delta` — изменение резерва. `sales_order_id` или `goods_receipt_id` связывает запись с документом. `performed_by` — исполнитель, `reason` — причина, `created_at` — время операции. |

Даты и время хранятся с часовым поясом. Цены хранятся как `NUMERIC(14, 2)`, суммы как `NUMERIC(24, 2)`. Модели возвращают `Decimal`. Для поиска и отчётов есть индексы по имени и цене товара, категориям, связям документов, статусу и дате заказа, дате поступления и истории операций по складу и времени. Уникальные ограничения также создают индексы.

## ER-диаграмма

```mermaid
erDiagram
    users ||..o{ auth_sessions : "имеет сессии"
    categories ||..o{ products : "классифицирует"
    products ||..o{ stocks : "имеет остатки"
    warehouses ||..o{ stocks : "хранит"
    customers ||..o{ sales_orders : "оформляет"
    users ||..o{ sales_orders : "создаёт"
    warehouses ||..o{ sales_orders : "исполняет"
    sales_orders ||..o{ sales_order_items : "содержит"
    sales_orders ||..o{ order_status_history : "имеет историю"
    users ||..o{ order_status_history : "меняет статус"
    products ||..o{ sales_order_items : "указан в заказе"
    suppliers ||..o{ goods_receipts : "поставляет"
    users ||..o{ goods_receipts : "регистрирует"
    users |o..o{ goods_receipts : "проводит"
    warehouses ||..o{ goods_receipts : "принимает"
    goods_receipts ||..o{ goods_receipt_items : "содержит"
    products ||..o{ goods_receipt_items : "указан в поступлении"
    products ||..o{ stock_movements : "имеет историю"
    warehouses ||..o{ stock_movements : "ведёт историю"
    users |o..o{ stock_movements : "выполняет"
    sales_orders |o..o{ stock_movements : "основание операции"
    goods_receipts |o..o{ stock_movements : "основание операции"
```

## Правила целостности

- Роли — `admin` (администратор), `manager` (менеджер), `warehouse_keeper` (кладовщик).
- Статусы заказов — `draft` (черновик), `confirmed` (подтверждён), `picking` (комплектуется), `ready_to_ship` (готов к отгрузке), `shipped` (отгружен), `cancelled` (отменён). Статусы поступления — `draft` и `posted`. PostgreSQL проверяет допустимые значения. Переходы между статусами относятся к бизнес-операциям.
- Ограничения остатков требуют `0 <= quantity_reserved <= quantity_on_hand`. Доступное количество вычисляется как разность факта и резерва.
- Цены и суммы неотрицательны, количество позиции строго положительно. PostgreSQL рассчитывает `line_total` как `quantity * unit_price`. Сумму заказа `total_amount` при изменении позиций должен обновлять сервис в той же транзакции.
- Архивирование товара устанавливает `is_active = false`. Позиции сохраняют ссылку на товар и собственную цену. Изменение цены каталога сохраняет прежнюю стоимость оформленной позиции.
- Типы движений — `receipt`, `shipment`, `reserve`, `release`, `write_off`, `adjustment`. Операция меняет факт, резерв или оба значения. Движение может ссылаться максимум на один документ. Списание и корректировка требуют причины.
- Складской сервис меняет остаток и записывает движение в одной транзакции. Статусы поступления — `draft`, `posted` и `cancelled`. Для прежних данных миграция сохраняет исходное время записи в `created_at`. Сведения о проведении и исполнителе у старых записей могут быть пустыми.

## Демонстрационные справочники

После миграций из корня проекта выполните:

```powershell
.\.venv\Scripts\python.exe -m backend.app.seed_demo
```

Скрипт добавляет восемь категорий, 24 товара, четырёх поставщиков, шесть клиентов с условными ИНН и склад `MAIN`. Он использует уникальные поля справочников как ключи и пропускает существующие записи с тем же ключом. Вся загрузка выполняется в одной транзакции.

Тесты с `OFFICESTOCK_TEST_POSTGRES=1` применяют миграции в отдельной временной схеме PostgreSQL. Для этого учётной записи тестового подключения нужно право создавать схемы.
