import asyncio
import random
import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Payment, PaymentStatus

SUCCESS_RATE = 0.9
MIN_DELAY_SECONDS = 2
MAX_DELAY_SECONDS = 5


async def emulate_gateway() -> PaymentStatus:
    delay = random.uniform(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)
    await asyncio.sleep(delay)
    if random.random() < SUCCESS_RATE:
        return PaymentStatus.succeeded
    return PaymentStatus.failed


async def process_payment(
    session: AsyncSession, payment_id: uuid.UUID
) -> Payment | None:
    payment = await session.get(Payment, payment_id)
    if payment is None:
        return None
    if payment.status != PaymentStatus.pending:
        return payment

    payment.status = await emulate_gateway()
    payment.processed_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(payment)
    return payment
