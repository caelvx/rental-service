# Rental Service API & QA Suite

Многоуровневый фреймворк автоматизации тестирования (API + E2E UI) на Python с отчётностью Allure и интеграцией в CI/CD. 

В качестве тестируемого приложения (System Under Test) используется асинхронный REST API сервис долгосрочной аренды недвижимости: собственники публикуют объекты и управляют заявками на заселение, а арендаторы ищут жильё по фильтрам и отслеживают статус откликов.

---

## Основной функционал (System Under Test)

* **Аутентификация и безопасность (JWT + Redis):**
  * Регистрация и вход по OAuth2 Password Flow (`Argon2` хэширование паролей).
  * Пара `access_token` + `refresh_token` с ротацией токенов при обновлении и мгновенным отзывом сессии (`/logout`) через Redis.
* **Каталог недвижимости (`Properties`):**
  * Полный CRUD с проверкой прав доступа (редактировать и удалять объявление может только владелец).
  * Динамическая фильтрация (город, диапазон цен, количество комнат, статус доступности) и пагинация (`limit`/`offset`).
  * Кэширование поисковой выдачи в Redis с автоматической инвалидацией при изменении данных.
* **Жизненный цикл заявок на аренду (`Rental Requests`):**
  * Защита от дублирующих заявок, заявок на собственное жилье и откликов на уже сданные квартиры.
  * **Транзакционное одобрение:** при подтверждении заявки собственником квартира автоматически снимается с публикации (`is_available = False`), а все остальные активные заявки на этот объект переводятся в статус `rejected`.

---

## Технологический стек

* **Backend:** Python 3.12, FastAPI, Pydantic v2 (`pydantic-settings`)
* **База данных и ORM:** PostgreSQL 16, SQLAlchemy 2.0 (асинхронный драйвер `asyncpg`), Alembic
* **Кэш и сессии:** Redis 7 (`redis.asyncio`)
* **Инфраструктура и пакеты:** Docker, Docker Compose, Poetry

---

## Фреймворк автотестов (QA Suite)

Помимо бизнес-логики бэкенда, в репозитории реализован полноценный фреймворк автоматизированного тестирования (API + E2E UI + БД + CI/CD):

* **Стек автоматизации:** `Pytest` (`pytest-asyncio`), `HTTPX` (`ASGITransport`), `Playwright` (Chromium E2E), `Allure Report`, `GitHub Actions CI`.
* **Изоляция тестового окружения (`tests/conftest.py`):** автоматическое пересоздание схемы PostgreSQL (`create_all` / `drop_all`), очистка изолированного индекса Redis (`/1`) и подмена зависимостей (`dependency_overrides`) перед каждым тестом.
* **Интеграционные и E2E API-тесты (`test_auth.py`, `test_rental_flow.py`):** проверка сквозных пользовательских сценариев (регистрация, JWT-ротация и отзыв токенов в Redis, жизненный цикл заявок на аренду и инвалидация кэша).
* **Техники тест-дизайна (`test_qa_api.py`):** параметризованные негативные проверки и анализ граничных значений (`@pytest.mark.parametrize`) с детализацией шагов в отчётах `Allure` (`@allure.feature`, `@allure.story`, `allure.step`).
* **Тестирование конкурентности (`asyncio.gather`):** имитация одновременных запросов от разных пользователей с независимыми сессиями БД для проверки защиты от race condition (`SELECT ... FOR UPDATE`).
* **E2E UI-тестирование (`test_ui_swagger.py`, `tests/pages/`):** реализация паттерна **Page Object Model (POM)**, запуск изолированного сервера `Uvicorn` в фоновом потоке и сквозная проверка сценария регистрации через Swagger UI в **Playwright** с использованием user-facing локаторов (`get_by_role`).
* **Отчётность, артефакты и CI/CD:** разметка шагов (`@allure.step`) для **Allure Report**, автоматическое прикрепление полных скриншотов экрана и интерактивных трассировок Playwright (`trace.zip`) при падении UI-тестов, а также выгрузка артефактов при сбоях в **GitHub Actions**.

---

## Архитектура проекта

Проект построен по принципу разделения ответственности (Layered Architecture):

```text
rental-service/
├── alembic/                  # Миграции базы данных
├── app/
│   ├── api/                  # Слой представления (HTTP-роутеры, зависимости, валидация прав)
│   │   ├── deps.py           # Dependency Injection (SessionDep, RedisDep, CurrentUser)
│   │   └── v1/               # Версионирование API (/api/v1)
│   ├── core/                 # Конфигурация (Settings) и утилиты безопасности (JWT, Argon2)
│   ├── db/                   # Инициализация движков PostgreSQL и Redis, базовые модели
│   ├── models/               # SQLAlchemy ORM модели (User, Property, RentalRequest)
│   ├── schemas/              # Pydantic-схемы валидации запросов и сериализации ответов
│   ├── services/             # Слой бизнес-логики и транзакций (изолирован от HTTP)
│   └── main.py               # Точка входа FastAPI и управление жизненным циклом (lifespan)
├── tests/                    # Интеграционные тесты с изолированными БД и Redis
├── docker-compose.yml
├── Dockerfile
└── pyproject.toml
```

---

## Быстрый старт (Docker)

### 1. Клонирование и настройка окружения
```bash
git clone https://github.com
cd rental-service
cp .env.example .env
```
*(При необходимости обновите `SECRET_KEY` в файле `.env`, например с помощью `openssl rand -hex 32`).*

### 2. Запуск контейнеров
```bash
docker compose up -d --build
```

### 3. Применение миграций базы данных
```bash
docker compose exec api alembic upgrade head
```

После запуска сервис доступен по адресам:
* **Интерактивная документация (Swagger UI):** http://localhost:8000/docs
* **Альтернативная документация (ReDoc):** http://localhost:8000/redoc
* **Healthcheck:** http://localhost:8000/health

---

## Запуск тестов

Для запуска интеграционных тестов используется отдельная база данных `rental_test_db` и изолированный индекс Redis (`/1`).

1. Создайте тестовую БД в контейнере PostgreSQL (единоразово):
   ```bash
   docker compose exec db psql -U postgres -c "CREATE DATABASE rental_test_db;"
   ```
2. Установите браузер Chromium для E2E UI-тестов на Playwright (единоразово):
   ```bash
   poetry run playwright install chromium
   ```

3. Запустите тесты с генерацией отчёта Allure:
   ```bash
   POSTGRES_HOST=localhost REDIS_HOST=localhost poetry run pytest -v --alluredir=allure-results
   ```

---

## Основные эндпоинты API (`/api/v1`)

| Метод | Эндпоинт | Описание | Доступ |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/register` | Регистрация нового пользователя | Публичный |
| `POST` | `/auth/login` | Получение `access` и `refresh` токенов | Публичный |
| `POST` | `/auth/refresh` | Ротация и обновление пары токенов | Публичный |
| `POST` | `/auth/logout` | Отзыв `refresh` токена в Redis | Публичный |
| `GET` | `/users/me` | Профиль текущего пользователя | Авторизованный |
| `GET` | `/properties` | Поиск жилья с фильтрами (кэшируется в Redis) | Публичный |
| `POST` | `/properties` | Создание нового объявления | Авторизованный |
| `PATCH` | `/properties/{id}` | Редактирование объявления | Владелец |
| `DELETE` | `/properties/{id}` | Удаление объявления | Владелец |
| `POST` | `/requests` | Подача заявки на аренду объекта | Авторизованный |
| `GET` | `/requests/sent` | Список отправленных заявок | Арендатор |
| `GET` | `/requests/incoming` | Входящие заявки на объекты владельца | Владелец |
| `POST` | `/requests/{id}/approve` | Одобрение заявки (снимает объект с публикации) | Владелец |
| `POST` | `/requests/{id}/reject` | Отклонение заявки | Владелец |
| `POST` | `/requests/{id}/cancel` | Отзыв своей заявки | Арендатор |