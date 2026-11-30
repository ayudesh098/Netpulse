from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import DEVICE_REPOSITORY
from app.db.collections import ensure_indexes
from app.db.mongo import close_mongo_client, get_db
from app.routes.devices import alerts_router, router as devices_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        if DEVICE_REPOSITORY == "mongo":
            ensure_indexes(get_db())
        yield
    finally:
        close_mongo_client()


app = FastAPI(title="Device API", lifespan=lifespan)
app.include_router(devices_router, prefix="/devices", tags=["devices"])
app.include_router(alerts_router, tags=["alerts"])


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}