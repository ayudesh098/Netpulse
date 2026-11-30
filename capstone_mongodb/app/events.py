from dataclasses import dataclass
from datetime import datetime, timezone

from app.models import AlertResponse
from app.repositories.device_repository import DeviceRepository


@dataclass(frozen=True)
class DeviceCreated:
    device_id: str
    name: str


def create_offline_alert(repository: DeviceRepository, device_id: str) -> None:
    alert = AlertResponse(
        device_id=device_id,
        message=f"Device {device_id} went offline.",
        timestamp=datetime.now(timezone.utc),
    )
    repository.save_alert(alert)