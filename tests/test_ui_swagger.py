import socket
import tempfile
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path

import allure
import pytest
import uvicorn
from playwright.sync_api import Page, sync_playwright
from redis.asyncio import Redis, from_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.redis import get_redis
from app.db.session import get_db
from app.main import app
from tests.conftest import TEST_REDIS_URL, TestSessionLocal


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_server_url():
    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with TestSessionLocal() as session:
            yield session

    async def override_get_redis() -> AsyncIterator[Redis]:
        client = from_url(TEST_REDIS_URL, encoding="utf-8", decode_responses=True)
        try:
            yield client
        finally:
            await client.aclose()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis

    port = _get_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    time.sleep(0.5)

    yield f"http://127.0.0.1:{port}"

    server.should_exit = True
    thread.join(timeout=2)
    app.dependency_overrides.clear()


@pytest.fixture
def browser_page(request: pytest.FixtureRequest) -> Page:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()

        yield page

        failed = hasattr(request.node, "rep_call") and request.node.rep_call.failed
        if failed:
            screenshot_bytes = page.screenshot(full_page=True)
            allure.attach(
                screenshot_bytes,
                name="failure_screenshot",
                attachment_type=allure.attachment_type.PNG,
            )

            with tempfile.TemporaryDirectory() as tmp_dir:
                trace_path = Path(tmp_dir) / "trace.zip"
                context.tracing.stop(path=str(trace_path))
                allure.attach.file(
                    str(trace_path),
                    name="playwright_trace",
                    extension="zip",
                )
        else:
            context.tracing.stop()

        context.close()
        browser.close()


@allure.feature("Swagger UI E2E")
@allure.story("User Registration via Browser")
def test_swagger_ui_register_flow(live_server_url: str, browser_page: Page):
    with allure.step("Open Swagger UI docs page"):
        browser_page.goto(f"{live_server_url}/docs")
        browser_page.wait_for_selector(".swagger-ui")

    with allure.step("Expand POST /api/v1/auth/register endpoint"):
        browser_page.locator(
            "#operations-Auth-register_api_v1_auth_register_post"
        ).click()
        browser_page.get_by_role("button", name="Try it out").click()

    with allure.step("Fill registration JSON and execute request"):
        textarea = browser_page.locator("textarea.body-param__text")
        textarea.fill(
            '{"email": "ui_test@example.com", "password": "strongpassword123", '
            '"full_name": "Playwright User", "phone": "+79990001122"}'
        )
        browser_page.get_by_role("button", name="Execute").click()

    with allure.step("Assert 201 Created response in UI"):
        response_code = browser_page.locator("tr.response td.response-col_status").first
        response_code.wait_for(state="visible", timeout=5000)
        assert "201" in response_code.inner_text()
        assert "ui_test@example.com" in browser_page.content()
