import sqlite3
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Alert, Device
from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate
from app.services.device_service import DeviceAlreadyExistsError


class MySqlDeviceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _device_response(device: Device) -> DeviceResponse:
        return DeviceResponse(
            device_id=device.device_id,
            name=device.name,
            device_type=device.device_type,
            ip_address=device.ip_address,
            status=device.status,
        )

    def add_device(self, device: DeviceCreate) -> DeviceResponse:
        stored = Device(
            device_id=device.device_id,
            name=device.name,
            device_type=device.device_type,
            ip_address=str(device.ip_address),
            status=device.status,
        )
        try:
            self._session.add(stored)
            self._session.commit()
            return self._device_response(stored)
        except IntegrityError as error:
            self._session.rollback()
            original = error.orig
            if (original.args and original.args[0] == 1062) or getattr(
                original, "sqlite_errorcode", None
            ) in (sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY, sqlite3.SQLITE_CONSTRAINT_UNIQUE):
                raise DeviceAlreadyExistsError(device.device_id) from error
            raise
        except Exception:
            self._session.rollback()
            raise

    def list_devices(self) -> list[DeviceResponse]:
        devices = self._session.scalars(select(Device).order_by(Device.created_at, Device.device_id))
        return [self._device_response(device) for device in devices]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        device = self._session.get(Device, device_id)
        return self._device_response(device) if device is not None else None

    def update_status(self, device_id: str, update: StatusUpdate) -> DeviceResponse:
        try:
            device = self._session.get(Device, device_id)
            if device is None:
                raise KeyError(device_id)
            device.status = update.status
            self._session.commit()
            return self._device_response(device)
        except Exception:
            self._session.rollback()
            raise

    def save_alert(self, alert: AlertResponse) -> None:
        timestamp = alert.timestamp
        if timestamp.tzinfo is not None:
            timestamp = timestamp.astimezone(timezone.utc).replace(tzinfo=None)
        try:
            self._session.add(Alert(device_id=alert.device_id, message=alert.message, timestamp=timestamp))
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

    def list_alerts(self) -> list[AlertResponse]:
        alerts = self._session.scalars(select(Alert).order_by(Alert.id))
        return [
            AlertResponse(
                device_id=alert.device_id,
                message=alert.message,
                timestamp=alert.timestamp.replace(tzinfo=timezone.utc),
            )
            for alert in alerts
        ]