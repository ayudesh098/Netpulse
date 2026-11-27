from datetime import datetime, timedelta, timezone

import pytest
from pymysql.err import IntegrityError as MySqlIntegrityError
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import Base
from app.models import AlertResponse, DeviceCreate, StatusUpdate
from app.repositories.mysql_device_repository import MySqlDeviceRepository
from app.services.device_service import DeviceAlreadyExistsError, DeviceService


@pytest.fixture
def repository():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield MySqlDeviceRepository(session)
    engine.dispose()


@pytest.fixture
def device():
    return DeviceCreate(device_id="RTR-101", name="Router", device_type="router", ip_address="192.168.10.1")


def test_repository_service_and_detached_responses(repository, device):
    service = DeviceService(repository)
    registered = service.register(device)
    registered.name = "Changed"
    assert service.get(device.device_id).name == "Router"
    assert service.list() == [service.get(device.device_id)]
    assert repository.get_device("missing") is None
    service.update_status(device.device_id, StatusUpdate(status="offline"))
    service.update_status(device.device_id, StatusUpdate(status="offline"))
    alerts = service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].timestamp.utcoffset() == timedelta(0)
    alerts[0].message = "Changed"
    assert service.list_alerts()[0].message != "Changed"


def test_duplicate_key_rolls_back(repository, device):
    repository.add_device(device)
    with pytest.raises(DeviceAlreadyExistsError):
        repository.add_device(device)
    assert repository.get_device(device.device_id) is not None


def test_mysql_duplicate_key_is_translated(repository, device, monkeypatch):
    def fail_commit():
        raise IntegrityError("insert", {}, MySqlIntegrityError(1062, "Duplicate entry"))

    monkeypatch.setattr(repository._session, "commit", fail_commit)
    with pytest.raises(DeviceAlreadyExistsError):
        repository.add_device(device)
    assert not repository._session.new


def test_other_mysql_insert_integrity_errors_are_not_translated(repository, device, monkeypatch):
    def fail_commit():
        raise IntegrityError("insert", {}, MySqlIntegrityError(1048, "Column cannot be null"))

    monkeypatch.setattr(repository._session, "commit", fail_commit)
    with pytest.raises(IntegrityError):
        repository.add_device(device)
    assert not repository._session.new


def test_failed_status_update_rolls_back(repository, device, monkeypatch):
    repository.add_device(device)

    def fail_commit():
        raise RuntimeError("write failed")

    monkeypatch.setattr(repository._session, "commit", fail_commit)
    with pytest.raises(RuntimeError):
        repository.update_status(device.device_id, StatusUpdate(status="offline"))
    assert repository.get_device(device.device_id).status == "online"


def test_other_integrity_errors_roll_back_without_becoming_duplicates(repository):
    alert = AlertResponse(device_id="missing", message="Offline", timestamp=datetime.now(timezone.utc))
    with pytest.raises(IntegrityError):
        repository.save_alert(alert)
    assert repository.list_alerts() == []


def test_alert_timestamps_are_stored_in_utc(repository, device):
    repository.add_device(device)
    timestamp = datetime(2026, 1, 1, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    repository.save_alert(AlertResponse(device_id=device.device_id, message="Offline", timestamp=timestamp))
    assert repository.list_alerts()[0].timestamp == timestamp.astimezone(timezone.utc)