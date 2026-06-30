from faststream.rabbit import (
    ExchangeType,
    RabbitBroker,
    RabbitExchange,
    RabbitQueue,
)

from app.config import get_settings

PAYMENTS_NEW_ROUTING_KEY = "payments.new"

payments_exchange = RabbitExchange(
    "payments", type=ExchangeType.DIRECT, durable=True
)

dead_letter_exchange = RabbitExchange(
    "payments.dlx", type=ExchangeType.DIRECT, durable=True
)

payments_new_queue = RabbitQueue(
    "payments.new",
    durable=True,
    routing_key=PAYMENTS_NEW_ROUTING_KEY,
    arguments={
        "x-dead-letter-exchange": "payments.dlx",
        "x-dead-letter-routing-key": "payments.dlq",
    },
)

dead_letter_queue = RabbitQueue(
    "payments.dlq",
    durable=True,
    routing_key="payments.dlq",
)


def create_broker() -> RabbitBroker:
    return RabbitBroker(get_settings().rabbitmq_url)
