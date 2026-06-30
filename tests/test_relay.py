import uuid

import pytest

from app import relay
from app.models import OutboxMessage, OutboxStatus


class FakeBroker:
    def __init__(self) -> None:
        self.published: list[dict] = []

    async def publish(self, payload, **kwargs):
        self.published.append(payload)


async def test_publish_pending_marks_sent(session_maker, monkeypatch):
    monkeypatch.setattr(relay, "session_factory", session_maker)

    async with session_maker() as session:
        message = OutboxMessage(
            aggregate_id=uuid.uuid4(),
            event_type="payment.created",
            payload={"payment_id": str(uuid.uuid4())},
        )
        session.add(message)
        await session.commit()

    broker = FakeBroker()
    published = await relay._publish_pending(broker)

    assert published == 1
    assert len(broker.published) == 1

    async with session_maker() as session:
        stored = (await session.execute(relay.select(OutboxMessage))).scalar_one()
        assert stored.status == OutboxStatus.sent
        assert stored.sent_at is not None


async def test_publish_pending_skips_already_sent(session_maker, monkeypatch):
    monkeypatch.setattr(relay, "session_factory", session_maker)

    broker = FakeBroker()
    published = await relay._publish_pending(broker)

    assert published == 0
    assert broker.published == []
