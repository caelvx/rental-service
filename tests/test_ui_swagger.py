import re
import socket
import threading
import time
from collections.abc import AsyncIterator, Generator
from pathlib import Path

import allure
import pytest
import uvicorn
from playwright.sync_api import Page, expect, sync_playwright
from redis.asyncio import Redis, from_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.redis import get_redis
from app.db.session import get_db
from app.main import app
from tests.conftest import TEST_REDIS_URL, TestSessionLocal
from tests.pages.swagger_page import SwaggerDocsPage


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_server_url() -> Generator[str]:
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
def browser_page(request: pytest.FixtureRequest) -> Generator[Page]:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()

        yield page

        setup_failed = (
            hasattr(request.node, "rep_setup") and request.node.rep_setup.failed
        )
        call_failed = hasattr(request.node, "rep_call") and request.node.rep_call.failed

        if setup_failed or call_failed:
            try:
                screenshot_bytes = page.screenshot(full_page=True, timeout=5000)
                allure.attach(
                    screenshot_bytes,
                    name="failure_screenshot",
                    attachment_type=allure.attachment_type.PNG,
                )
            except Exception as exc:
                print(f"Failed to capture failure screenshot: {exc}")

            traces_dir = Path("traces")
            traces_dir.mkdir(exist_ok=True)
            safe_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", request.node.name)
            trace_path = traces_dir / f"{safe_name}.zip"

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
@allure.story("User Registration via Browser (POM)")
def test_swagger_ui_register_flow(live_server_url: str, browser_page: Page) -> None:
    swagger_page = SwaggerDocsPage(browser_page, live_server_url)

    swagger_page.open()
    expect(swagger_page.swagger_container).to_be_visible()

    swagger_page.register_user(
        email="ui_test@example.com",
        password="strongpassword123",
        full_name="Playwright User",
        phone="+79990001122",
    )

    expect(swagger_page.response_status_cell).to_contain_text("201", timeout=5000)
    expect(swagger_page.response_body_block).to_contain_text("ui_test@example.com")
