# Payments Service Test Task hh.ru

Микросервис асинхронной обработки платежей: приём заявок через HTTP, обработка через
эмулятор платёжного шлюза и уведомление клиента по webhook. Доставка событий
гарантируется через Outbox pattern; окончательно упавшие сообщения уходят в Dead Letter
Queue.

## Стек

FastAPI + Pydantic v2 · SQLAlchemy 2.0 (async) · PostgreSQL · RabbitMQ (FastStream) ·
Alembic · Docker Compose

## Архитектура

Сервисы:

- **api** — HTTP-эндпоинты; создаёт платёж и запись в `outbox` в одной транзакции.
- **outbox-relay** — опрашивает таблицу `outbox`, публикует новые события в RabbitMQ,
  помечает их `sent`.
- **consumer** — единственный обработчик: читает `payments.new`, эмулирует обработку,
  обновляет статус, отправляет webhook с повторными попытками.

## Запуск

```bash
cp .env.example .env
docker compose up --build
```

Поднимутся пять контейнеров: `postgres`, `rabbitmq`, `api`, `consumer`, `outbox-relay`.
Миграции применяются автоматически при старте `api`.

- API: http://localhost:8000 (Swagger UI: http://localhost:8000/docs)
- RabbitMQ Management: http://localhost:15672 (guest/guest)

## Аутентификация

Все эндпоинты требуют заголовок `X-API-Key`. Значение задаётся в `.env` (`API_KEY`,
по умолчанию `api-key`).

## Примеры

### Создание платежа

```bash
curl -i -X POST http://localhost:8000/api/v1/payments \
  -H "X-API-Key: api-key" \
  -H "Idempotency-Key: order-42" \
  -H "Content-Type: application/json" \
  -d '{
    "amount": "1500.00",
    "currency": "RUB",
    "description": "Order #42",
    "metadata": {"order_id": 42},
    "webhook_url": "https://webhook.site/your-uuid"
  }'
```

Ответ `202 Accepted`:

```json
{
  "payment_id": "1d9b...",
  "status": "pending",
  "created_at": "2026-06-30T10:00:00+00:00"
}
```

Повторный запрос с тем же `Idempotency-Key` вернёт тот же `payment_id` и не создаст
дубль.

### Получение платежа

```bash
curl -s http://localhost:8000/api/v1/payments/<payment_id> \
  -H "X-API-Key: api-key"
```

```json
{
  "payment_id": "1d9b...",
  "amount": "1500.00",
  "currency": "RUB",
  "description": "Order #42",
  "metadata": {"order_id": 42},
  "status": "succeeded",
  "idempotency_key": "order-42",
  "webhook_url": "https://webhook.site/your-uuid",
  "created_at": "2026-06-30T10:00:00+00:00",
  "processed_at": "2026-06-30T10:00:03+00:00"
}
```

### Webhook

После обработки consumer отправляет `POST` на `webhook_url`:

```json
{
  "payment_id": "1d9b...",
  "status": "succeeded",
  "processed_at": "2026-06-30T10:00:03+00:00"
}
```

## Гарантии

- **Outbox pattern** — событие пишется в таблицу `outbox` в одной транзакции с платежом;
  отдельный `outbox-relay` публикует его в RabbitMQ и помечает `sent`. Падение брокера в
  момент создания платежа не теряет событие.
- **Идемпотентность** — `Idempotency-Key` имеет уникальный констрейнт в БД; повтор
  возвращает существующий платёж.
- **Retry** — отправка webhook повторяется 3 раза с экспоненциальной задержкой.
- **Dead Letter Queue** — сообщение, обработка которого завершилась исключением (в т.ч.
  webhook, не доставленный после 3 попыток), отклоняется без requeue и попадает в
  `payments.dlq` через dead-letter-exchange. Бизнес-статус `failed` (10% эмуляции) —
  штатный исход и в DLQ не отправляется.

## Статусы платежа

- `pending` — создан, ожидает обработки.
- `succeeded` — обработан успешно (90% эмуляции).
- `failed` — отклонён шлюзом (10% эмуляции).

## Тесты


Покрыты ключевые пути: идемпотентность и запись в outbox, публикация relay, эмуляция
обработки (оба исхода), ретраи webhook.