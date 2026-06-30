import logging

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import get_settings
from app.models import Payment

logger = logging.getLogger("webhook")
_http_client = httpx.AsyncClient(timeout=10.0)


class WebhookDeliveryError(Exception):
    pass


def _build_payload(payment: Payment) -> dict:
    return {
        "payment_id": str(payment.id),
        "status": payment.status.value,
        "processed_at": payment.processed_at.isoformat()
        if payment.processed_at
        else None,
    }


async def _post_once(url: str, payload: dict) -> None:
    response = await _http_client.post(url, json=payload)
    if response.status_code >= 400:
        raise WebhookDeliveryError(
            f"webhook returned status {response.status_code}"
        )


async def send_webhook(payment: Payment) -> None:
    if not payment.webhook_url:
        return

    settings = get_settings()
    payload = _build_payload(payment)

    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(settings.webhook_max_retries),
        wait=wait_exponential(multiplier=settings.webhook_backoff_base),
        retry=retry_if_exception_type((httpx.HTTPError, WebhookDeliveryError)),
        reraise=True,
    ):
        with attempt:
            await _post_once(payment.webhook_url, payload)
            logger.info("webhook delivered for payment %s", payment.id)
