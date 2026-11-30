import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.routes.devices as device_routes
from app.db.session import Base, get_db
from app.main import app
from app.models import DeviceCreate, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import get_service
from app.services.device_service import DeviceService


@pytest.fixture
def client():
    service = DeviceService(InMemoryDeviceRepository())
    app.dependency_overrides[get_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_walkthrough_and_errors(client):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/devices", json=device).status_code == 201
    assert client.post("/devices", json=device).status_code == 409
    assert client.get("/devices").json() == [device]
    assert client.get("/devices/RTR-101").json() == device
    assert client.get("/devices/missing").status_code == 404
    assert client.patch("/devices/missing/status", json={"status": "offline"}).status_code == 404
    for _ in range(2):
        response = client.patch("/devices/RTR-101/status", json={"status": "offline"})
        assert response.status_code == 200
        assert response.json()["status"] == "offline"
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == "RTR-101"


def test_cors_preflight_for_vite_origin(client):
    response = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


@pytest.mark.parametrize(
    "field,value",
    [("ip_address", "::1"), ("ip_address", "999.1.1.1"), ("device_type", "desktop"), ("status", "unknown")],
)
def test_invalid_device_returns_422(client, field, value):
    device = {"device_id": "RTR-101", "name": "Router", "device_type": "router", "ip_address": "192.168.10.1"}
    device[field] = value
    assert client.post("/devices", json=device).status_code == 422


def test_openapi_contract(client):
    schema = client.get("/openapi.json").json()
    assert sum(len(methods) for methods in schema["paths"].values()) == 6
    for path, method, success, error, detail in [
        ("/devices", "post", "201", "409", "Device ID already exists"),
        ("/devices/{device_id}", "get", "200", "404", "Device not found"),
        ("/devices/{device_id}/status", "patch", "200", "404", "Device not found"),
    ]:
        responses = schema["paths"][path][method]["responses"]
        assert success in responses
        assert responses[error]["content"]["application/json"]["example"] == {"detail": detail}

    schemas = schema["components"]["schemas"]
    for example in schemas["DeviceCreate"]["examples"]:
        DeviceCreate.model_validate(example)
    assert schemas["DeviceCreate"]["examples"]
    for example in schemas["StatusUpdate"]["examples"]:
        StatusUpdate.model_validate(example)
    assert {example["status"] for example in schemas["StatusUpdate"]["examples"]} == {"online", "offline"}


def test_mysql_repository_dependency_across_requests(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    closed_sessions = []

    def get_test_db():
        with Session(engine) as database:
            try:
                yield database
            finally:
                closed_sessions.append(database)

    monkeypatch.setattr(device_routes, "DEVICE_REPOSITORY", "mysql")
    app.dependency_overrides[get_db] = get_test_db
    try:
        with TestClient(app) as client:
            device = {"device_id": "RTR-101", "name": "Router", "device_type": "router", "ip_address": "192.168.10.1"}
            assert client.post("/devices", json=device).status_code == 201
            assert client.post("/devices", json=device).status_code == 409
            assert client.get("/devices/RTR-101").json()["status"] == "online"
            assert client.patch("/devices/RTR-101/status", json={"status": "offline"}).status_code == 200
            assert client.patch("/devices/RTR-101/status", json={"status": "offline"}).status_code == 200
            assert len(client.get("/alerts").json()) == 1
            assert client.get("/devices/missing").status_code == 404
        assert len(closed_sessions) == 7
        assert len({id(database) for database in closed_sessions}) == 7
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()