from datetime import timedelta

import pytest

from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def repository() -> InMemoryDeviceRepository:
    return InMemoryDeviceRepository()


@pytest.fixture
def service(repository: InMemoryDeviceRepository) -> DeviceService:
    return DeviceService(repository)


def make_device(device_id: str, status: str = "online") -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
        status=status,
    )


def test_register_device(service: DeviceService) -> None:
    device = service.register(make_device("RTR-101"))

    assert device.device_id == "RTR-101"
    assert device.status == "online"
    assert service.get("RTR-101") == device
    assert service.list() == [device]


def test_register_duplicate_device_raises(service: DeviceService) -> None:
    device = make_device("RTR-101")
    service.register(device)

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device)


def test_get_missing_device_raises(service: DeviceService) -> None:
    with pytest.raises(DeviceNotFoundError):
        service.get("missing-device")


def test_initial_offline_registration_does_not_create_alert(
    service: DeviceService,
) -> None:
    device = service.register(make_device("RTR-102", status="offline"))

    assert device.status == "offline"
    assert service.list_alerts() == []


def test_online_to_offline_transition_creates_one_utc_alert(
    service: DeviceService,
) -> None:
    device = service.register(make_device("RTR-103"))

    service.update_status(device.device_id, "offline")

    alerts = service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == device.device_id
    assert "went offline" in alerts[0].message
    assert alerts[0].timestamp.utcoffset() == timedelta(0)


def test_repeated_offline_update_does_not_create_another_alert(
    service: DeviceService,
) -> None:
    device = service.register(make_device("RTR-104"))

    service.update_status(device.device_id, "offline")
    service.update_status(device.device_id, "offline")

    assert len(service.list_alerts()) == 1