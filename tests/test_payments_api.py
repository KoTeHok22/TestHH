import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.config import get_settings
from app.db import get_session
from app.main import app
from app.models import OutboxMessage


@pytest_asyncio.fixture
async def client(session_maker):
    async def override_get_session():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


def _headers(idempotency_key: str = "key-1") -> dict:
    return {
        "X-API-Key": get_settings().api_key,
        "Idempotency-Key": idempotency_key,
    }


def _body() -> dict:
    return {
        "amount": "100.00",
        "currency": "RUB",
        "description": "test",
        "metadata": {"order": 1},
        "webhook_url": "https://example.com/hook",
    }


async def test_create_payment_returns_202(client):
    response = await client.post(
        "/api/v1/payments", json=_body(), headers=_headers()
    )
    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "pending"
    assert "payment_id" in data
    assert "created_at" in data


async def test_create_payment_writes_outbox(client, session_maker):
    await client.post("/api/v1/payments", json=_body(), headers=_headers())
    async with session_maker() as session:
        count = await session.scalar(select(func.count()).select_from(OutboxMessage))
    assert count == 1


async def test_idempotency_returns_same_payment(client):
    first = await client.post(
        "/api/v1/payments", json=_body(), headers=_headers("dup-key")
    )
    second = await client.post(
        "/api/v1/payments", json=_body(), headers=_headers("dup-key")
    )
    assert first.json()["payment_id"] == second.json()["payment_id"]


async def test_idempotency_does_not_duplicate_outbox(client, session_maker):
    await client.post("/api/v1/payments", json=_body(), headers=_headers("dup-key"))
    await client.post("/api/v1/payments", json=_body(), headers=_headers("dup-key"))
    async with session_maker() as session:
        count = await session.scalar(select(func.count()).select_from(OutboxMessage))
    assert count == 1


async def test_missing_api_key_returns_401(client):
    response = await client.post(
        "/api/v1/payments",
        json=_body(),
        headers={"Idempotency-Key": "key-x"},
    )
    assert response.status_code == 401


async def test_get_unknown_payment_returns_404(client):
    response = await client.get(
        "/api/v1/payments/00000000-0000-0000-0000-000000000000",
        headers={"X-API-Key": get_settings().api_key},
    )
    assert response.status_code == 404


async def test_get_payment_returns_details(client):
    created = await client.post(
        "/api/v1/payments", json=_body(), headers=_headers("get-key")
    )
    payment_id = created.json()["payment_id"]
    response = await client.get(
        f"/api/v1/payments/{payment_id}",
        headers={"X-API-Key": get_settings().api_key},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["payment_id"] == payment_id
    assert data["amount"] == "100.00"
    assert data["metadata"] == {"order": 1}
