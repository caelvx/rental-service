import asyncio
from collections.abc import AsyncIterator
from datetime import date, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.redis import get_redis
from app.db.session import get_db
from app.main import app
from tests.conftest import TestSessionLocal


async def _register_and_get_headers(
    client: AsyncClient, email: str, name: str
) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "full_name": name},
    )
    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "password123"},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_full_rental_workflow(client: AsyncClient):
    owner_headers = await _register_and_get_headers(
        client, "owner@example.com", "Владелец"
    )
    tenant1_headers = await _register_and_get_headers(
        client, "tenant1@example.com", "Арендатор 1"
    )
    tenant2_headers = await _register_and_get_headers(
        client, "tenant2@example.com", "Арендатор 2"
    )

    prop_resp = await client.post(
        "/api/v1/properties",
        headers=owner_headers,
        json={
            "title": "Уютная двушка в центре",
            "description": "Свежий ремонт, вся техника",
            "city": "Екатеринбург",
            "address": "ул. Ленина, 50",
            "price_per_month": "45000.00",
            "deposit": "20000.00",
            "rooms": 2,
            "area_sqm": 54.5,
        },
    )
    assert prop_resp.status_code == 201
    property_id = prop_resp.json()["id"]

    list_resp = await client.get(
        "/api/v1/properties", params={"city": "Екатеринбург", "rooms": 2}
    )
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    self_req = await client.post(
        "/api/v1/requests",
        headers=owner_headers,
        json={
            "property_id": property_id,
            "move_in_date": str(date.today() + timedelta(days=5)),
        },
    )
    assert self_req.status_code == 400

    move_in = str(date.today() + timedelta(days=7))
    req1_resp = await client.post(
        "/api/v1/requests",
        headers=tenant1_headers,
        json={
            "property_id": property_id,
            "move_in_date": move_in,
            "message": "Сниму на год",
        },
    )
    req2_resp = await client.post(
        "/api/v1/requests",
        headers=tenant2_headers,
        json={
            "property_id": property_id,
            "move_in_date": move_in,
            "message": "Готов заехать завтра",
        },
    )
    assert req1_resp.status_code == 201
    assert req2_resp.status_code == 201
    req1_id = req1_resp.json()["id"]
    req2_id = req2_resp.json()["id"]

    approve_resp = await client.post(
        f"/api/v1/requests/{req1_id}/approve",
        headers=owner_headers,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"

    t2_reqs = await client.get("/api/v1/requests/sent", headers=tenant2_headers)
    assert t2_reqs.json()[0]["id"] == req2_id
    assert t2_reqs.json()[0]["status"] == "rejected"

    available_after = await client.get("/api/v1/properties")
    assert len(available_after.json()) == 0


async def test_concurrent_request_approval_race_condition(redis_session):

    async def override_get_independent_db() -> AsyncIterator[AsyncSession]:
        async with TestSessionLocal() as session:
            yield session

    async def override_get_redis():
        return redis_session

    app.dependency_overrides[get_db] = override_get_independent_db
    app.dependency_overrides[get_redis] = override_get_redis

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            owner_headers = await _register_and_get_headers(
                ac, "race_owner@example.com", "Владелец"
            )
            t1_headers = await _register_and_get_headers(
                ac, "race_t1@example.com", "Арендатор 1"
            )
            t2_headers = await _register_and_get_headers(
                ac, "race_t2@example.com", "Арендатор 2"
            )

            prop_resp = await ac.post(
                "/api/v1/properties",
                headers=owner_headers,
                json={
                    "title": "Квартира для теста гонки",
                    "city": "Москва",
                    "address": "ул. Тверская, 1",
                    "price_per_month": "80000.00",
                    "deposit": "80000.00",
                    "rooms": 1,
                    "area_sqm": 40.0,
                },
            )
            property_id = prop_resp.json()["id"]

            move_in = str(date.today() + timedelta(days=3))
            r1 = await ac.post(
                "/api/v1/requests",
                headers=t1_headers,
                json={"property_id": property_id, "move_in_date": move_in},
            )
            r2 = await ac.post(
                "/api/v1/requests",
                headers=t2_headers,
                json={"property_id": property_id, "move_in_date": move_in},
            )
            req1_id = r1.json()["id"]
            req2_id = r2.json()["id"]

            resp1, resp2 = await asyncio.gather(
                ac.post(f"/api/v1/requests/{req1_id}/approve", headers=owner_headers),
                ac.post(f"/api/v1/requests/{req2_id}/approve", headers=owner_headers),
            )

            statuses = sorted([resp1.status_code, resp2.status_code])
            assert statuses == [200, 400]
    finally:
        app.dependency_overrides.clear()
