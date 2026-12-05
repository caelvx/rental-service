from httpx import AsyncClient


async def test_register_and_login_flow(client: AsyncClient):
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "ivan@example.com",
            "password": "strongpassword123",
            "full_name": "Иван Иванов",
            "phone": "+79991234567",
        },
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["email"] == "ivan@example.com"

    dup_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "ivan@example.com",
            "password": "strongpassword123",
            "full_name": "Иван Иванов",
        },
    )
    assert dup_resp.status_code == 400

    login_resp = await client.post(
        "/api/v1/auth/login",
        data={"username": "ivan@example.com", "password": "strongpassword123"},
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens

    me_resp = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["full_name"] == "Иван Иванов"


async def test_refresh_rotation_and_logout(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "anna@example.com",
            "password": "strongpassword123",
            "full_name": "Анна Смирнова",
        },
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        data={"username": "anna@example.com", "password": "strongpassword123"},
    )
    old_refresh = login_resp.json()["refresh_token"]

    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert refresh_resp.status_code == 200
    new_refresh = refresh_resp.json()["refresh_token"]
    assert new_refresh != old_refresh

    replay_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert replay_resp.status_code == 401

    logout_resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_refresh},
    )
    assert logout_resp.status_code == 204

    after_logout_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert after_logout_resp.status_code == 401
