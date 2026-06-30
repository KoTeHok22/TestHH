import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.broker import (
    PAYMENTS_NEW_ROUTING_KEY,
    create_broker,
    dead_letter_exchange,
    dead_letter_queue,
    payments_exchange,
    payments_new_queue,
)
from app.config import get_settings
from app.db import session_factory
from app.models import OutboxMessage, OutboxStatus

logger = logging.getLogger("relay")


async def _claim_new_messages(session: AsyncSession) -> list[OutboxMessage]:
    result = await session.execute(
        select(OutboxMessage)
        .where(OutboxMessage.status == OutboxStatus.new)
        .order_by(OutboxMessage.created_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    return list(result.scalars().all())


async def _publish_pending(broker) -> int:
    async with session_factory() as session:
        async with session.begin():
            messages = await _claim_new_messages(session)
            for msg in messages:
                await broker.publish(
                    msg.payload,
                    exchange=payments_exchange,
                    routing_key=PAYMENTS_NEW_ROUTING_KEY,
                )
                msg.status = OutboxStatus.sent
                msg.sent_at = datetime.now(timezone.utc)
    return len(messages)


async def _declare_topology(broker) -> None:
    await broker.declare_exchange(payments_exchange)
    await broker.declare_exchange(dead_letter_exchange)
    await broker.declare_queue(payments_new_queue)
    await broker.declare_queue(dead_letter_queue)


async def _connect_with_retry(broker, max_attempts: int = 30, delay: float = 2.0) -> None:
    for attempt in range(1, max_attempts + 1):
        try:
            await broker.connect()
            return
        except Exception:
            if attempt == max_attempts:
                raise
            logger.warning(
                "broker connection failed (attempt %s/%s), retrying in %ss",
                attempt,
                max_attempts,
                delay,
            )
            await asyncio.sleep(delay)


async def run() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    broker = create_broker()
    await _connect_with_retry(broker)
    await _declare_topology(broker)
    logger.info("outbox relay started")
    try:
        while True:
            try:
                published = await _publish_pending(broker)
                if published:
                    logger.info("published %s outbox messages", published)
            except Exception:
                logger.exception("outbox publish cycle failed, retrying")
            await asyncio.sleep(settings.outbox_poll_interval)
    finally:
        await broker.close()


if __name__ == "__main__":
    asyncio.run(run())
