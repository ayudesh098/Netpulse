from app.config import DEVICE_REPOSITORY
from app.db.mongo import get_db
from app.repositories.device_repository import DeviceRepository, InMemoryDeviceRepository
from app.repositories.mongo_device_repository import MongoDeviceRepository


def create_device_repository() -> DeviceRepository:
    if DEVICE_REPOSITORY == "mongo":
        return MongoDeviceRepository(get_db())
    if DEVICE_REPOSITORY == "memory":
        return InMemoryDeviceRepository()
    raise ValueError(f"Unsupported DEVICE_REPOSITORY: {DEVICE_REPOSITORY}")