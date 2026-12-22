# OfficeStock

Курсовой проект для автоматизации оптовой торговли офисной мебелью со склада. API поддерживает вход, управление учётными записями и проверку прав.

## Первый запуск

Нужны Python 3.11+, Node.js 20.19+ в ветке 20.x или 22.12+, npm, Docker и Docker Compose. Выполняйте команды PowerShell из корня проекта.

1. Создайте `.env` из шаблона, если его ещё нет. Задайте локальный пароль в `POSTGRES_PASSWORD`. Случайный пароль можно сгенерировать командой `py -3 -c "import secrets; print(secrets.token_hex(24))"`.

   ```powershell
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   ```

2. Запустите PostgreSQL, установите зависимости и примените миграции.

   ```powershell
   docker compose up -d --wait db
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade "pip>=26.2"
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
   .\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
   ```

   Compose публикует PostgreSQL на `127.0.0.1:55432`. Для отдельного экземпляра PostgreSQL задайте его адрес и реквизиты в `.env`, включая `POSTGRES_PORT`, затем выполните команды для Python и Alembic.

3. Запустите API в первом терминале.

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn backend.app.main:create_app --factory --reload
   ```

4. Запустите Vite во втором терминале.

   ```powershell
   npm --prefix frontend ci
   npm --prefix frontend run dev
   ```

Откройте [OfficeStock](http://localhost:5173) или [Swagger UI](http://127.0.0.1:8000/docs). Если Vite выбрал другой порт, используйте адрес из терминала.

Структура React-приложения, настройка прокси и запуск браузерных тестов описаны в [docs/frontend.md](docs/frontend.md).

Для входа задайте `AUTH_JWT_SECRET`, создайте администратора и откройте Swagger. Команды и описание прав приведены в [docs/auth.md](docs/auth.md).

Маршруты каталога и справочников, параметры поиска и демоданные описаны в [docs/catalog.md](docs/catalog.md).

Остатки, поступления, журнал движений и запуск демонстрационного склада описаны в [docs/warehouse.md](docs/warehouse.md).

Оптовые заказы, переходы статусов, резервирование и демонаполнение описаны в [docs/orders.md](docs/orders.md).

В разделе «Отчёты» доступны таблицы, графики и выгрузка CSV. Матрица доступа, источники показателей и параметры API описаны в [docs/reports.md](docs/reports.md).

Для защиты курсовой подготовлены [сценарий демонстрации и скриншоты](docs/demo.md), а также [итоговый аудит](docs/final_audit.md).

## Проверки

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:8000/api/health/db
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini current --check-heads
$env:OFFICESTOCK_TEST_POSTGRES = '1'
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:OFFICESTOCK_TEST_POSTGRES
npm --prefix frontend run build
```

`GET /api/health` проверяет API. `GET /api/health/db` выполняет `SELECT 1` и возвращает HTTP 503 при недоступности PostgreSQL. Без `OFFICESTOCK_TEST_POSTGRES=1` Pytest пропускает интеграционные проверки PostgreSQL.

Остановите Uvicorn и Vite через `Ctrl+C`. Команда `docker compose stop db` остановит PostgreSQL с сохранением данных. Тома PostgreSQL используют реквизиты, заданные при первой инициализации базы.

Описание компонентов находится в [docs/architecture.md](docs/architecture.md). Схема базы, ER-диаграмма и команда загрузки демонстрационных данных описаны в [docs/database.md](docs/database.md).
