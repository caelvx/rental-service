import json

import allure
from playwright.sync_api import Page


class SwaggerDocsPage:
    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.url = f"{base_url}/docs"

        self.swagger_container = page.locator(".swagger-ui")
        self.register_endpoint_block = page.locator(
            "#operations-Auth-register_api_v1_auth_register_post"
        )
        self.try_it_out_button = page.get_by_role("button", name="Try it out")
        self.request_body_textarea = page.locator("textarea.body-param__text")
        self.execute_button = page.get_by_role("button", name="Execute")
        self.response_status_cell = page.locator(
            "tr.response td.response-col_status"
        ).first
        self.response_body_block = page.locator(
            "tr.response td.response-col_description"
        ).first

    @allure.step("Open Swagger UI documentation page")
    def open(self) -> None:
        self.page.goto(self.url)

    @allure.step("Register new user via Swagger UI ({email})")
    def register_user(
        self, email: str, password: str, full_name: str, phone: str
    ) -> None:
        self.register_endpoint_block.click()
        self.try_it_out_button.click()

        payload = json.dumps(
            {
                "email": email,
                "password": password,
                "full_name": full_name,
                "phone": phone,
            }
        )
        self.request_body_textarea.fill(payload)
        self.execute_button.click()
