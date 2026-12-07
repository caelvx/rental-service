import allure
import pytest
from httpx import AsyncClient


@allure.feature("Properties API")
@allure.story("Validation & Negative Testing")
@pytest.mark.parametrize(
    "payload, expected_status, case_description",
    [
        (
            {
                "title": "Ab",
                "city": "Москва",
                "address": "ул. Пушкина, 1",
                "price_per_month": "50000",
                "rooms": 1,
                "area_sqm": 30.0,
            },
            422,
            "Title shorter than min_length",
        ),
        (
            {
                "title": "Нормальная квартира",
                "city": "Москва",
                "address": "ул. Пушкина, 1",
                "price_per_month": "-1000",
                "rooms": 1,
                "area_sqm": 30.0,
            },
            422,
            "Negative price_per_month",
        ),
        (
            {
                "title": "Нормальная квартира",
                "city": "Москва",
                "address": "ул. Пушкина, 1",
                "price_per_month": "50000",
                "rooms": 0,
                "area_sqm": 30.0,
            },
            422,
            "Zero rooms boundary check",
        ),
    ],
)
async def test_create_property_validation_negative(
    client: AsyncClient, payload: dict, expected_status: int, case_description: str
):
    allure.dynamic.title(f"Negative property creation: {case_description}")

    with allure.step("Register and authenticate property owner"):
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "qa_owner@example.com",
                "password": "password123",
                "full_name": "QA Owner",
            },
        )
        login = await client.post(
            "/api/v1/auth/login",
            data={"username": "qa_owner@example.com", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    with allure.step(f"Send invalid payload ({case_description})"):
        resp = await client.post("/api/v1/properties", headers=headers, json=payload)

    with allure.step(f"Verify status code is {expected_status}"):
        assert resp.status_code == expected_status
