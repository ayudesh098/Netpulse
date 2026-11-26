# NetPulse

NetPulse is a small modular monolith: one FastAPI application registers devices and records offline transitions in memory. It does not ping devices or use a database. Data is lost when the process restarts; run one server process for this exercise.

## Setup and start

From the project root on Linux or macOS:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

On Windows, activate with `.venv\Scripts\activate` instead. Select the `.venv` interpreter in VS Code. Open http://127.0.0.1:8000/docs for Swagger or http://127.0.0.1:8000/openapi.json for the generated API contract. Run tests with `python -m pytest -q` from the project root.

## Swagger walkthrough

For a clean run, restart the server after code edits. In `POST /devices`, select Try it out and execute:

```json
{
  "device_id": "RTR-101",
  "name": "Branch Router",
  "device_type": "router",
  "ip_address": "192.168.10.1",
  "status": "online"
}
```

Expect 201. In `PATCH /devices/{device_id}/status`, enter `RTR-101` and submit `{"status":"offline"}` twice. Both requests return 200. `GET /alerts` returns exactly one alert; registering the same ID again returns 409. If the ID already exists, restart or use `RTR-102`.

## Architecture

- Routes validate requests through models, call the service, and translate business errors into HTTP responses.
- The service enforces duplicate and missing-device rules and detects online-to-offline transitions.
- The repository owns the in-memory dictionaries and lists and returns copies to protect stored data.
- The event function creates a UTC-timestamped alert and saves it through the repository.

FastAPI generates `/openapi.json` from route declarations and Pydantic models, including examples and response codes, and uses it to render Swagger UI. A future database repository can implement the same methods and be injected into the service without changing its business rules. All layers are deployed together as one application, making this a modular monolith.