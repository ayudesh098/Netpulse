from __future__ import annotations

from uuid import uuid4

from app.errors import DeviceAlreadyExistsError, DeviceNotFoundError
from app.events import DeviceCreated, create_offline_alert
from app.models import AlertResponse, DeviceCreate, DeviceResponse
from app.repositories.device_repository import DeviceRepository


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self.repository = repository
        self.events: list[DeviceCreated] = []

    def register(self, device: DeviceCreate | DeviceResponse) -> DeviceResponse:
        if isinstance(device, DeviceCreate):
            device_id = device.device_id if device.device_id is not None else str(uuid4())
            device = DeviceResponse(
                device_id=device_id,
                **device.model_dump(exclude={"device_id"}),
            )
        if self.repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(f"Device {device.device_id} already exists")

        device = self.repository.add_device(device)
        self.events.append(DeviceCreated(device_id=device.device_id, name=device.name))
        return device

    def list(self) -> list[DeviceResponse]:
        return self.repository.list_devices()

    def get(self, device_id: str) -> DeviceResponse:
        device = self.repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(f"Device {device_id} was not found")
        return device

    def list_alerts(self) -> list[AlertResponse]:
        return self.repository.list_alerts()

    def update_status(self, device_id: str, status: str) -> DeviceResponse:
        existing_device = self.get(device_id)
        updated_device = self.repository.update_status(device_id, status)
        if updated_device is None:
            raise DeviceNotFoundError(f"Device {device_id} was not found")

        if existing_device.status == "online" and updated_device.status == "offline":
            create_offline_alert(self.repository, device_id)
        return updated_device