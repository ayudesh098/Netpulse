from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pymongo.errors import DuplicateKeyError

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.errors import DeviceAlreadyExistsError
from app.models import AlertResponse, DeviceResponse
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.mongo_device_repository import MongoDeviceRepository


@pytest.fixture
def mongo_repository() -> tuple[MongoDeviceRepository, Mock, Mock]:
    devices = Mock()
    alerts = Mock()
    database = {DEVICES_COLLECTION: devices, ALERTS_COLLECTION: alerts}
    return MongoDeviceRepository(database), devices, alerts  # type: ignore[arg-type]


def make_device(status: str = "online") -> DeviceResponse:
    return DeviceResponse(
        device_id="RTR-101",
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
        status=status,
    )


def test_add_device_maps_duplicate_key_to_domain_error(
    mongo_repository: tuple[MongoDeviceRepository, Mock, Mock],
) -> None:
    repository, devices, _ = mongo_repository
    device = make_device()
    devices.insert_one.side_effect = DuplicateKeyError("duplicate key")

    with pytest.raises(DeviceAlreadyExistsError):
        repository.add_device(device)


def test_device_reads_and_status_updates_exclude_mongo_id(
    mongo_repository: tuple[MongoDeviceRepository, Mock, Mock],
) -> None:
    repository, devices, _ = mongo_repository
    document = {
        "_id": object(),
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "offline",
    }
    devices.find.return_value = [document]
    devices.find_one.return_value = document
    devices.update_one.return_value = SimpleNamespace(matched_count=1)

    listed = repository.list_devices()
    found = repository.get_device("RTR-101")
    updated = repository.update_status("RTR-101", "offline")

    assert listed == [make_device("offline")]
    assert found == make_device("offline")
    assert updated == make_device("offline")
    assert not hasattr(listed[0], "_id")
    devices.update_one.assert_called_once_with(
        {"device_id": "RTR-101"},
        {"$set": {"status": "offline"}},
    )


def test_alert_methods_serialize_and_strip_mongo_id(
    mongo_repository: tuple[MongoDeviceRepository, Mock, Mock],
) -> None:
    repository, _, alerts = mongo_repository
    alert = AlertResponse(
        device_id="RTR-101",
        message="Device RTR-101 went offline.",
        timestamp=datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    alerts.find.return_value.sort.return_value = [{
        "_id": object(),
        "device_id": alert.device_id,
        "message": alert.message,
        "timestamp": alert.timestamp,
    }]

    assert repository.save_alert(alert) == alert
    listed = repository.list_alerts()

    assert listed == [alert]
    assert not hasattr(listed[0], "_id")


def test_repository_factory_supports_memory_and_mongo(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.repositories.factory as factory

    monkeypatch.setattr(factory, "DEVICE_REPOSITORY", "memory")
    assert isinstance(factory.create_device_repository(), InMemoryDeviceRepository)

    monkeypatch.setattr(factory, "DEVICE_REPOSITORY", "mongo")
    monkeypatch.setattr(
        factory,
        "get_db",
        lambda: {DEVICES_COLLECTION: Mock(), ALERTS_COLLECTION: Mock()},
    )
    assert isinstance(factory.create_device_repository(), MongoDeviceRepository)