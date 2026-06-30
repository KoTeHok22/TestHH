import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.schemas import PaymentAccepted, PaymentCreate, PaymentRead
from app.security import require_api_key
from app.services import payments as payments_service

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])


@router.post(
    "",
    response_model=PaymentAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
async def create_payment(
    data: PaymentCreate,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_session),
) -> PaymentAccepted:
    payment = await payments_service.create_payment(session, data, idempotency_key)
    return PaymentAccepted.model_validate(payment)


@router.get(
    "/{payment_id}",
    response_model=PaymentRead,
    dependencies=[Depends(require_api_key)],
)
async def get_payment(
    payment_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> PaymentRead:
    payment = await payments_service.get_payment(session, payment_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )
    return PaymentRead.model_validate(payment)
