import pytest

from app.models import DeviceCreate, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def service():
    return DeviceService(InMemoryDeviceRepository())


@pytest.fixture
def device():
    return DeviceCreate(
        device_id="RTR-101",
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
    )


def test_registration_and_list(service, device):
    registered = service.register(device)
    assert registered.device_id == "RTR-101"
    assert service.get("RTR-101") == registered
    assert service.list() == [registered]


def test_duplicate_registration(service, device):
    service.register(device)
    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device)


def test_missing_device(service):
    with pytest.raises(DeviceNotFoundError):
        service.get("missing")
    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing", StatusUpdate(status="offline"))


def test_initial_offline_registration_has_no_alert(service, device):
    registered = service.register(device.model_copy(update={"status": "offline"}))
    assert registered.status == "offline"
    assert service.list_alerts() == []


def test_online_to_offline_creates_one_alert(service, device):
    service.register(device)
    assert service.update_status("RTR-101", StatusUpdate(status="offline")).status == "offline"
    alerts = service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == "RTR-101"
    assert alerts[0].timestamp.utcoffset().total_seconds() == 0


def test_repeated_offline_does_not_create_another_alert(service, device):
    service.register(device)
    service.update_status("RTR-101", StatusUpdate(status="offline"))
    alerts = service.list_alerts()
    assert len(alerts) == 1
    service.update_status("RTR-101", StatusUpdate(status="offline"))
    assert service.list_alerts() == alerts
    service.update_status("RTR-101", StatusUpdate(status="online"))
    service.update_status("RTR-101", StatusUpdate(status="offline"))
    assert len(service.list_alerts()) == 2


def test_returned_objects_cannot_mutate_storage(service, device):
    registered = service.register(device)
    registered.status = "offline"
    service.list()[0].name = "Changed"
    assert service.get("RTR-101").status == "online"
    assert service.get("RTR-101").name == "Branch Router"
    service.update_status("RTR-101", StatusUpdate(status="offline"))
    service.list_alerts()[0].message = "Changed"
    assert service.list_alerts()[0].message != "Changed"