import asyncio
import logging
import uuid

from faststream import AckPolicy, FastStream

from app.broker import (
    create_broker,
    dead_letter_exchange,
    dead_letter_queue,
    payments_exchange,
    payments_new_queue,
)
from app.db import session_factory
from app.services.processing import process_payment
from app.services.webhook import send_webhook

logger = logging.getLogger("consumer")

broker = create_broker()
app = FastStream(broker)


@app.after_startup
async def declare_topology() -> None:
    await broker.declare_exchange(payments_exchange)
    await broker.declare_exchange(dead_letter_exchange)
    await broker.declare_queue(payments_new_queue)
    await broker.declare_queue(dead_letter_queue)


@broker.subscriber(payments_new_queue, exchange=payments_exchange, ack_policy=AckPolicy.REJECT_ON_ERROR)
async def handle_payment(message: dict) -> None:
    payment_id = uuid.UUID(message["payment_id"])
    async with session_factory() as session:
        payment = await process_payment(session, payment_id)
    if payment is None:
        logger.warning("payment %s not found, skipping", payment_id)
        return
    logger.info("payment %s processed: %s", payment_id, payment.status.value)
    await send_webhook(payment)


@broker.subscriber(dead_letter_queue, exchange=dead_letter_exchange)
async def handle_dlq(message: dict) -> None:
    logger.error("dead letter message: %s", message)


async def _run_with_retry() -> None:
    max_attempts = 30
    delay = 2.0
    for attempt in range(1, max_attempts + 1):
        try:
            await app.run()
            return
        except Exception:
            if attempt == max_attempts:
                raise
            logger.warning(
                "broker connection failed (attempt %s/%s), retrying in %ss",
                attempt, max_attempts, delay,
            )
            await asyncio.sleep(delay)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_run_with_retry())
