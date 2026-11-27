# NetPulse

NetPulse is a small modular monolith: one FastAPI application registers devices and records offline transitions. It does not ping devices. Storage defaults to memory, where data is lost when the process restarts and is not shared across server processes; MySQL storage is also available.

## Setup and start

From the project root on Linux or macOS:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

On Windows, activate with `.venv\Scripts\activate` instead. Select the `.venv` interpreter in VS Code. Open http://127.0.0.1:8000/docs for Swagger or http://127.0.0.1:8000/openapi.json for the generated API contract. Run tests with `python -m pytest -q` from the project root.

Configure MySQL in a local `.env` using `.env.example` as a template, and set `DEVICE_REPOSITORY=mysql` to enable it. `DATABASE_URL`, when set, takes precedence over `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`; leave it empty to build the URL from those settings. Set `DEVICE_REPOSITORY=memory` to use in-memory storage without connecting to MySQL.

## Database migrations

Before applying migrations, ensure MySQL is running, the configured database already exists, and the configured user has access and schema modification privileges. From the project root with the virtual environment active:

```sh
alembic upgrade head
alembic current
alembic history --verbose
```

`alembic current` shows the applied revision; `alembic history --verbose` lists the available migration history. Migrations create database tables; set `DEVICE_REPOSITORY=mysql` separately to use them.

## Swagger walkthrough

In `POST /devices`, select Try it out and execute:

```json
{
  "device_id": "RTR-101",
  "name": "Branch Router",
  "device_type": "router",
  "ip_address": "192.168.10.1",
  "status": "online"
}
```

Expect 201. In `PATCH /devices/{device_id}/status`, enter `RTR-101` and submit `{"status":"offline"}` twice. Both requests return 200. `GET /alerts` returns exactly one alert; registering the same ID again returns 409. If the ID already exists, use a new ID.

## Architecture

- Routes validate requests through models, call the service, and translate business errors into HTTP responses.
- The service enforces duplicate and missing-device rules and detects online-to-offline transitions.
- The selected repository stores devices and alerts in memory or MySQL and returns domain objects.
- The event function creates a UTC-timestamped alert and saves it through the repository.

FastAPI generates `/openapi.json` from route declarations and Pydantic models, including examples and response codes, and uses it to render Swagger UI. Both repositories implement the same methods, so the service's business rules remain unchanged. All layers are deployed together as one application, making this a modular monolith.