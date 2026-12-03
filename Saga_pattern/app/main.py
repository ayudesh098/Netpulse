"""FastAPI entry point for the NetPulse Saga lab."""

import os
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.sagas.database import build_engine, build_session_factory, initialize_database
from app.sagas.models import SagaExecution
from app.sagas.orchestrator import TargetOnboardingSaga


class OnboardTargetRequest(BaseModel):
    target_ip: str
    worker_id: str = "worker-default"


class OnboardTargetResponse(BaseModel):
    saga_id: str
    correlation_id: str
    status: str
    current_step_index: int
    error_reason: str | None = None


def create_app(database_url: str | None = None) -> FastAPI:
    engine = build_engine(database_url or os.getenv("DATABASE_URL", "sqlite:///./netpulse.db"))
    initialize_database(engine)
    session_factory = build_session_factory(engine)
    saga = TargetOnboardingSaga(session_factory)
    application = FastAPI(title="NetPulse Saga Lab", version="0.1.0")
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.onboarding_saga = saga

    @application.post("/targets/onboard", response_model=OnboardTargetResponse)
    def onboard_target(request: OnboardTargetRequest) -> dict[str, Any]:
        result = saga.run(request.model_dump())
        return {
            "saga_id": result.saga_id,
            "correlation_id": result.correlation_id,
            "status": result.status,
            "current_step_index": result.current_step_index,
            "error_reason": result.error_reason,
        }

    @application.get("/sagas/{saga_id}", response_model=OnboardTargetResponse)
    def get_saga(saga_id: str) -> dict[str, Any]:
        with session_factory() as session:
            result = session.scalar(select(SagaExecution).where(SagaExecution.saga_id == saga_id))
            if result is None:
                raise HTTPException(status_code=404, detail="Saga not found")
            return {
                "saga_id": result.saga_id,
                "correlation_id": result.correlation_id,
                "status": result.status,
                "current_step_index": result.current_step_index,
                "error_reason": result.error_reason,
            }

    @application.post("/sagas/{saga_id}/resume-compensation", response_model=OnboardTargetResponse)
    def resume_compensation(saga_id: str) -> dict[str, Any]:
        try:
            result = saga.resume_failed_compensation(saga_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "saga_id": result.saga_id,
            "correlation_id": result.correlation_id,
            "status": result.status,
            "current_step_index": result.current_step_index,
            "error_reason": result.error_reason,
        }

    return application


app = create_app()