import uuid

import pytest

from app.models import Payment, PaymentStatus
from app.services import processing


async def _make_payment(session) -> uuid.UUID:
    payment = Payment(
        amount="50.00",
        currency="USD",
        idempotency_key=str(uuid.uuid4()),
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment.id


async def test_process_payment_succeeded(session, monkeypatch):
    monkeypatch.setattr(processing.asyncio, "sleep", _noop_sleep)
    monkeypatch.setattr(processing.random, "uniform", lambda a, b: 0)
    monkeypatch.setattr(processing.random, "random", lambda: 0.0)

    payment_id = await _make_payment(session)
    result = await processing.process_payment(session, payment_id)

    assert result.status == PaymentStatus.succeeded
    assert result.processed_at is not None


async def test_process_payment_failed(session, monkeypatch):
    monkeypatch.setattr(processing.asyncio, "sleep", _noop_sleep)
    monkeypatch.setattr(processing.random, "uniform", lambda a, b: 0)
    monkeypatch.setattr(processing.random, "random", lambda: 0.99)

    payment_id = await _make_payment(session)
    result = await processing.process_payment(session, payment_id)

    assert result.status == PaymentStatus.failed


async def test_process_unknown_payment_returns_none(session, monkeypatch):
    monkeypatch.setattr(processing.asyncio, "sleep", _noop_sleep)
    result = await processing.process_payment(session, uuid.uuid4())
    assert result is None


async def _noop_sleep(_seconds):
    return None
