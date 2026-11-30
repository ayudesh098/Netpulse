from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


class DeviceFields(BaseModel):
    name: str
    device_type: Literal["router", "switch", "server"]
    ip_address: str
    location: str | None = None
    status: Literal["online", "offline"] = "online"

    @field_validator("ip_address")
    @classmethod
    def validate_ip_address(cls, value: str) -> str:
        try:
            IPv4Address(value)
        except ValueError as error:
            raise ValueError("ip_address must be a valid IPv4 address") from error
        return value


class DeviceCreate(DeviceFields):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "device_id": "RTR-101",
                    "name": "Branch Router",
                    "device_type": "router",
                    "ip_address": "192.168.10.1",
                    "location": "Branch Office",
                    "status": "online",
                }
            ]
        }
    )

    device_id: str | None = None


class DeviceResponse(DeviceFields):
    device_id: str


class StatusUpdate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "offline"}]})

    status: Literal["online", "offline"]


class AlertResponse(BaseModel):
    device_id: str
    message: str
    timestamp: datetime