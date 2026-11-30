from datetime import datetime
from ipaddress import IPv4Address
from typing import Any, Literal, Mapping, NotRequired, TypedDict

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.models import AlertResponse, DeviceResponse


class DeviceDocument(TypedDict):
    device_id: str
    name: str
    device_type: Literal["router", "switch", "server"]
    ip_address: str
    status: Literal["online", "offline"]
    location: NotRequired[str | None]


class AlertDocument(TypedDict):
    device_id: str
    message: str
    timestamp: datetime


def device_to_document(device: DeviceResponse) -> DeviceDocument:
    return {
        "device_id": device.device_id,
        "name": device.name,
        "device_type": device.device_type,
        "ip_address": device.ip_address,
        "status": device.status,
        "location": device.location,
    }


def device_from_document(document: Mapping[str, Any]) -> DeviceResponse:
    return DeviceResponse(
        device_id=document["device_id"],
        name=document["name"],
        device_type=document["device_type"],
        ip_address=str(IPv4Address(document["ip_address"])),
        status=document["status"],
        location=document.get("location"),
    )


def alert_to_document(alert: AlertResponse) -> AlertDocument:
    return {
        "device_id": alert.device_id,
        "message": alert.message,
        "timestamp": alert.timestamp,
    }


def alert_from_document(document: Mapping[str, Any]) -> AlertResponse:
    return AlertResponse(
        device_id=document["device_id"],
        message=document["message"],
        timestamp=document["timestamp"],
    )


def ensure_indexes(db: Database) -> None:
    db[DEVICES_COLLECTION].create_index(
        [("device_id", ASCENDING)],
        unique=True,
        name="device_id_1",
    )
    db[ALERTS_COLLECTION].create_index(
        [("device_id", ASCENDING)],
        name="device_id_1",
    )
    db[ALERTS_COLLECTION].create_index(
        [("timestamp", DESCENDING)],
        name="timestamp_-1",
    )