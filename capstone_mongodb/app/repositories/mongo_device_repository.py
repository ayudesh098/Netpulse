from pymongo import ASCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.db.collections import (
    alert_from_document,
    alert_to_document,
    device_from_document,
    device_to_document,
)
from app.errors import DeviceAlreadyExistsError
from app.models import AlertResponse, DeviceResponse, StatusUpdate


class MongoDeviceRepository:
    def __init__(self, database: Database) -> None:
        self._devices = database[DEVICES_COLLECTION]
        self._alerts = database[ALERTS_COLLECTION]

    def add_device(self, device: DeviceResponse) -> DeviceResponse:
        try:
            self._devices.insert_one(device_to_document(device))
        except DuplicateKeyError as error:
            raise DeviceAlreadyExistsError(
                f"Device {device.device_id} already exists"
            ) from error
        return device.model_copy(deep=True)

    def list_devices(self) -> list[DeviceResponse]:
        documents = self._devices.find({}, {"_id": False})
        return [device_from_document(document) for document in documents]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        document = self._devices.find_one(
            {"device_id": device_id},
            {"_id": False},
        )
        return device_from_document(document) if document is not None else None

    def update_status(self, device_id: str, status: str) -> DeviceResponse | None:
        validated_status = StatusUpdate(status=status).status
        result = self._devices.update_one(
            {"device_id": device_id},
            {"$set": {"status": validated_status}},
        )
        if result.matched_count == 0:
            return None
        return self.get_device(device_id)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        self._alerts.insert_one(alert_to_document(alert))
        return alert.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        documents = self._alerts.find({}, {"_id": False}).sort("timestamp", ASCENDING)
        return [alert_from_document(document) for document in documents]