import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxMessage, Payment
from app.schemas import PaymentCreate

PAYMENT_CREATED_EVENT = "payment.created"


async def get_payment(session: AsyncSession, payment_id: uuid.UUID) -> Payment | None:
    return await session.get(Payment, payment_id)


async def _find_by_idempotency_key(
    session: AsyncSession, idempotency_key: str
) -> Payment | None:
    result = await session.execute(
        select(Payment).where(Payment.idempotency_key == idempotency_key)
    )
    return result.scalar_one_or_none()


async def create_payment(
    session: AsyncSession, data: PaymentCreate, idempotency_key: str
) -> Payment:
    existing = await _find_by_idempotency_key(session, idempotency_key)
    if existing is not None:
        return existing

    payment = Payment(
        id=uuid.uuid4(),
        amount=data.amount,
        currency=data.currency,
        description=data.description,
        payment_metadata=data.metadata,
        idempotency_key=idempotency_key,
        webhook_url=str(data.webhook_url) if data.webhook_url else None,
    )
    session.add(payment)

    outbox = OutboxMessage(
        aggregate_id=payment.id,
        event_type=PAYMENT_CREATED_EVENT,
        payload={"payment_id": str(payment.id)},
    )
    session.add(outbox)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        conflicting = await _find_by_idempotency_key(session, idempotency_key)
        if conflicting is not None:
            return conflicting
        raise
    await session.refresh(payment)
    return payment
