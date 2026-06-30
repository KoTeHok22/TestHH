import uuid
from types import SimpleNamespace

import pytest

from app.models import Payment, PaymentStatus
from app.services import webhook


def _make_payment(webhook_url: str | None) -> Payment:
    return Payment(
        id=uuid.uuid4(),
        amount="10.00",
        currency="EUR",
        idempotency_key=str(uuid.uuid4()),
        status=PaymentStatus.succeeded,
        webhook_url=webhook_url,
    )


async def test_webhook_skipped_without_url():
    payment = _make_payment(None)
    await webhook.send_webhook(payment)


async def test_webhook_delivered_on_success(monkeypatch):
    calls = {"count": 0}

    async def fake_post(url, payload):
        calls["count"] += 1

    monkeypatch.setattr(webhook, "_post_once", fake_post)
    payment = _make_payment("https://example.com/hook")
    await webhook.send_webhook(payment)
    assert calls["count"] == 1


async def test_webhook_retries_three_times_then_raises(monkeypatch):
    calls = {"count": 0}

    async def failing_post(url, payload):
        calls["count"] += 1
        raise webhook.WebhookDeliveryError("boom")

    settings = SimpleNamespace(webhook_max_retries=3, webhook_backoff_base=0)
    monkeypatch.setattr(webhook, "_post_once", failing_post)
    monkeypatch.setattr(webhook, "get_settings", lambda: settings)

    payment = _make_payment("https://example.com/hook")
    with pytest.raises(webhook.WebhookDeliveryError):
        await webhook.send_webhook(payment)
    assert calls["count"] == 3
