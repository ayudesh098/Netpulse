from datetime import datetime, timezone

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.db.collections import (
    alert_from_document,
    alert_to_document,
    device_from_document,
    device_to_document,
    ensure_indexes,
)
from app.models import AlertResponse, DeviceResponse


class RecordingCollection:
    def __init__(self) -> None:
        self.indexes: dict[str, tuple[object, dict[str, object]]] = {}

    def create_index(self, keys: object, **options: object) -> str:
        name = str(options["name"])
        specification = (keys, options)
        existing = self.indexes.get(name)
        if existing is not None and existing != specification:
            raise AssertionError(f"Index {name} was redefined")
        self.indexes[name] = specification
        return name


class RecordingDatabase:
    def __init__(self) -> None:
        self.collections: dict[str, RecordingCollection] = {}

    def __getitem__(self, collection_name: str) -> RecordingCollection:
        if collection_name not in self.collections:
            self.collections[collection_name] = RecordingCollection()
        return self.collections[collection_name]


def test_document_helpers_round_trip_api_models() -> None:
    device = DeviceResponse(
        device_id="RTR-101",
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
        location="Branch Office",
    )
    alert = AlertResponse(
        device_id="RTR-101",
        message="Device RTR-101 went offline.",
        timestamp=datetime(2026, 11, 30, tzinfo=timezone.utc),
    )

    assert device_from_document({**device_to_document(device), "_id": "mongo-id"}) == device
    assert alert_from_document({**alert_to_document(alert), "_id": "mongo-id"}) == alert


def test_legacy_device_document_defaults_missing_location() -> None:
    legacy_document = {
        "device_id": "RTR-100",
        "name": "Legacy Router",
        "device_type": "router",
        "ip_address": "192.168.10.2",
        "status": "online",
    }

    assert device_from_document(legacy_document).location is None


def test_ensure_indexes_is_idempotent_and_device_id_is_unique() -> None:
    database = RecordingDatabase()

    ensure_indexes(database)  # type: ignore[arg-type]
    first_pass = {
        name: collection.indexes.copy()
        for name, collection in database.collections.items()
    }
    ensure_indexes(database)  # type: ignore[arg-type]

    assert database.collections[DEVICES_COLLECTION].indexes == first_pass[DEVICES_COLLECTION]
    assert database.collections[ALERTS_COLLECTION].indexes == first_pass[ALERTS_COLLECTION]
    assert set(database.collections[DEVICES_COLLECTION].indexes) == {"device_id_1"}
    assert set(database.collections[ALERTS_COLLECTION].indexes) == {
        "device_id_1",
        "timestamp_-1",
    }
    device_id_index = database.collections[DEVICES_COLLECTION].indexes["device_id_1"]
    assert device_id_index[0] == [("device_id", 1)]
    assert device_id_index[1]["unique"] is True