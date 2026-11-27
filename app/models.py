from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal

from pydantic import BaseModel, ConfigDict


class DeviceCreate(BaseModel):
    device_id: str
    name: str
    device_type: Literal["router", "switch", "server"]
    ip_address: IPv4Address
    status: Literal["online", "offline"] = "online"

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "device_id": "RTR-101",
                    "name": "Branch Router",
                    "device_type": "router",
                    "ip_address": "192.168.10.1",
                    "status": "online",
                }
            ]
        }
    )


class DeviceResponse(DeviceCreate):
    pass


class StatusUpdate(BaseModel):
    status: Literal["online", "offline"]

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "offline"}, {"status": "online"}]}
    )


class AlertResponse(BaseModel):
    device_id: str
    message: str
    timestamp: datetime