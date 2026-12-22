# Демонстрация OfficeStock

OfficeStock объединяет каталог офисной мебели, справочники, склад и оптовые заказы. В демонстрации можно проследить, как поступление увеличивает остаток, подтверждение заказа создаёт резерв, а отгрузка списывает товар и снимает резерв.

## Подготовка

Используйте отдельную локальную базу. На чистой установке задайте `POSTGRES_DB=officestock_demo` в `.env` перед первым запуском Compose. Если PostgreSQL уже содержит рабочую базу, создайте отдельную базу `officestock_demo` в PostgreSQL и задайте `$env:POSTGRES_DB = 'officestock_demo'` в терминале с командами миграции, наполнения и запуска API. Первичная установка описана в [README](../README.md), настройка пароля PostgreSQL и JWT-ключа — в [инструкции авторизации](auth.md#настройка).

```powershell
docker compose up -d --wait db
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python.exe -m backend.app.create_user --demo
.\.venv\Scripts\python.exe -m backend.app.seed_demo --orders-actor demo-admin
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:create_app --factory --reload
```

Перед запуском Vite во втором терминале убедитесь, что FastAPI слушает порт 8000.

```powershell
npm --prefix frontend run dev
```

Откройте [OfficeStock](http://127.0.0.1:5173/). Для `demo-admin`, `demo-manager` и `demo-warehouse` пароли вводятся при создании учётных записей. Скрипт наполнения создаёт вымышленные справочники, документы и заказы с разными статусами. При повторном запуске демооперации сохраняют текущие записи и остатки.

## Сквозной показ

| Шаг | Что сделать | Что показать |
|---|---|---|
| 1 | Администратор создаёт категорию, товар с ценой 120,50 ₽ и поставщика. | Каталог показывает нулевой доступный остаток. |
| 2 | Администратор создаёт и проводит поступление на 20 единиц. | На складе факт 20, резерв 0, доступно 20. |
| 3 | Администратор создаёт организацию-клиента. Менеджер создаёт заказ на 5 единиц и подтверждает его. | Факт 20, резерв 5, доступно 15. Стоимость заказа 602,50 ₽. |
| 4 | Кладовщик начинает и завершает комплектование, затем отгружает заказ. | Факт 15, резерв 0, доступно 15. Журнал содержит поступление, резервирование и отгрузку. |
| 5 | Менеджер открывает карточку и отчёт «Продажи», фильтрует по клиенту, выгружает CSV. | Четыре перехода статуса, одна отгрузка, стоимость 602,50 ₽ в отчёте и CSV. |
| 6 | Менеджер открывает реестр заказов. Кладовщик показывает операции склада. | В реестре можно выбрать статус, а на складе указать причину списания или корректировки. |

Для повторения проверки в изолированной базе запустите в корне проекта:

```powershell
.\.venv\Scripts\python.exe scripts/audit_runtime.py
.\.venv\Scripts\python.exe frontend/tests/run_e2e.py audit.spec.ts
```

## Скриншоты для руководства пользователя

Снимки сделаны в Playwright на изолированной базе во время сквозного сценария. Их можно обновить, задав `OFFICESTOCK_AUDIT_SCREENSHOTS` как абсолютный путь к каталогу снимков перед запуском браузерного теста.

| Страница | Файл |
|---|---|
| Вход | [01-login.png](screenshots/01-login.png) |
| Главная панель | [02-dashboard.png](screenshots/02-dashboard.png) |
| Каталог | [03-catalog.png](screenshots/03-catalog.png) |
| Категории | [04-categories.png](screenshots/04-categories.png) |
| Поставщики | [05-suppliers.png](screenshots/05-suppliers.png) |
| Поступления | [06-receipts.png](screenshots/06-receipts.png) |
| Склад | [07-warehouse.png](screenshots/07-warehouse.png) |
| Клиенты | [08-customers.png](screenshots/08-customers.png) |
| Пользователи | [09-users.png](screenshots/09-users.png) |
| Журнал движений | [10-movements.png](screenshots/10-movements.png) |
| Карточка заказа | [11-order.png](screenshots/11-order.png) |
| Отчёт по продажам | [12-reports.png](screenshots/12-reports.png) |
