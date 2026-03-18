# Фоновая репликация баз данных

ETL-пайплайн для репликации данных из PostgreSQL в MongoDB в фоновом режиме.

## Компоненты

- **PostgreSQL 15** — реляционная БД-источник
- **MongoDB 6** — NoSQL БД-приёмник
- **Replicator** — Python-сервис синхронизации (cron)

## Быстрый старт

1. Настроить `.env` файл в корне проекта:

```
# PostgreSQL
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_USER=admin
POSTGRES_PASSWORD=secret
POSTGRES_DB=shop

# MongoDB
MONGO_HOST=mongodb
MONGO_PORT=27017
MONGO_DB=shop_replica

# Replication settings
REPLICATION_INTERVAL_MINUTES=1
BATCH_SIZE=1000
LOG_LEVEL=INFO
STATE_FILE=/app/state/last_sync.txt
```

2. Запустить сервисы:

```bash
docker compose up --build -d
```

3. Проверить логи:

```bash
docker compose logs -f replicator
```

## Структура данных

### PostgreSQL

```
customers ──< orders ──< order_items >── products
```

- `customers` → `orders` — один-ко-многим
- `orders` ↔ `products` через `order_items` — многие-ко-многим
- Все таблицы содержат поле `deleted_at` (soft delete)

### MongoDB

Каждая таблица реплицируется в отдельную коллекцию. Позиции заказа денормализованы внутри документа заказа:

```json
{
  "_id": 10,
  "customer_id": 1,
  "status": "completed",
  "total_amount": 76500.0,
  "deleted": false,
  "items": [
    { "product_id": 1, "product_name": "Ноутбук", "quantity": 1, "unit_price": 75000.0 }
  ]
}
```

## Реализованные функции

- [x] Таблица `products` и связь `orders ↔ products` (many-to-many)
- [x] Конфигурация через `.env`
- [x] Soft delete — поле `deleted_at` синхронизируется, в MongoDB флаг `deleted: true`
- [x] Идемпотентность — `upsert=True`, повторный запуск не создаёт дубликаты

## Остановка

```bash
# Остановить контейнеры
docker compose down

# Остановить и удалить volumes
docker compose down -v
```