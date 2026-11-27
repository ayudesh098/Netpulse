from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import DEVICE_REPOSITORY
from app.db.session import get_db
from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.mysql_device_repository import MySqlDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)

router = APIRouter()
_service = DeviceService(InMemoryDeviceRepository())


def get_service(db: Session = Depends(get_db)) -> DeviceService:
    if DEVICE_REPOSITORY == "memory":
        return _service
    if DEVICE_REPOSITORY == "mysql":
        return DeviceService(MySqlDeviceRepository(db))
    raise ValueError(f"Unsupported DEVICE_REPOSITORY: {DEVICE_REPOSITORY}")


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {
            "description": "Device ID already exists",
            "content": {"application/json": {"example": {"detail": "Device ID already exists"}}},
        }
    },
)
async def register_device(device: DeviceCreate, service: DeviceService = Depends(get_service)):
    try:
        return service.register(device)
    except DeviceAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail="Device ID already exists") from error


@router.get("/devices", response_model=list[DeviceResponse])
async def list_devices(service: DeviceService = Depends(get_service)):
    return service.list()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={
        404: {
            "description": "Device not found",
            "content": {"application/json": {"example": {"detail": "Device not found"}}},
        }
    },
)
async def get_device(device_id: str, service: DeviceService = Depends(get_service)):
    try:
        return service.get(device_id)
    except DeviceNotFoundError as error:
        raise HTTPException(status_code=404, detail="Device not found") from error


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={
        404: {
            "description": "Device not found",
            "content": {"application/json": {"example": {"detail": "Device not found"}}},
        }
    },
)
async def update_device_status(
    device_id: str, update: StatusUpdate, service: DeviceService = Depends(get_service)
):
    try:
        return service.update_status(device_id, update)
    except DeviceNotFoundError as error:
        raise HTTPException(status_code=404, detail="Device not found") from error


@router.get("/alerts", response_model=list[AlertResponse])
async def list_alerts(service: DeviceService = Depends(get_service)):
    return service.list_alerts()


@router.get("/health")
async def health():
    return {"status": "ok"}