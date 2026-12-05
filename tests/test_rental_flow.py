from datetime import date, timedelta

from httpx import AsyncClient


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
