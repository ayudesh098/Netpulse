"""Orchestrated target onboarding Saga with bounded compensation recovery."""

import logging
import random
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from app.sagas.errors import SagaStepError
from app.sagas.models import (
    OutboxEvent,
    SagaDeadLetter,
    SagaExecution,
    SagaStepLog,
    utc_now,
)
from app.sagas.steps import SagaSteps

logger = logging.getLogger(__name__)

FORWARD_STEPS = ("register_node", "assign_probe_slot", "enable_alert_rule")
COMPENSATION_STEPS = {
    "register_node": "deactivate_node",
    "assign_probe_slot": "release_probe_slot",
    "enable_alert_rule": "disable_alert_rule",
}
COMPENSATION_FORWARD_STEP = {
    "deactivate_node": "register_node",
    "release_probe_slot": "assign_probe_slot",
    "disable_alert_rule": "enable_alert_rule",
}


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    initial_delay: float = 0.1
    max_delay: float = 2.0
    jitter: float = 0.1

    def delay(self, failed_attempt: int, random_value: float) -> float:
        base = min(self.max_delay, self.initial_delay * (2 ** (failed_attempt - 1)))
        return base + random_value * min(self.jitter, self.max_delay - base)


class TargetOnboardingSaga:
    def __init__(
        self,
        session_factory: Callable[[], Any],
        steps: SagaSteps | None = None,
        retry_policy: RetryPolicy | None = None,
        sleeper: Callable[[float], None] = time.sleep,
        random_value: Callable[[], float] = random.random,
    ) -> None:
        self.session_factory = session_factory
        self.steps = steps or SagaSteps(session_factory)
        self.retry_policy = retry_policy or RetryPolicy()
        self.sleeper = sleeper
        self.random_value = random_value

    def run(self, payload: dict[str, Any], correlation_id: str | None = None) -> SagaExecution:
        saga_id = str(uuid.uuid4())
        correlation_id = correlation_id or str(uuid.uuid4())
        with self.session_factory() as session, session.begin():
            saga = SagaExecution(
                saga_id=saga_id,
                correlation_id=correlation_id,
                workflow_type="TARGET_ONBOARDING",
                status="PENDING",
                payload_json=payload,
                current_step_index=0,
            )
            session.add(saga)
        self._set_saga_state(saga_id, "RUNNING", 0, None)

        completed: list[str] = []
        for index, step_name in enumerate(FORWARD_STEPS):
            try:
                self.steps.execute(saga_id, step_name, "FORWARD", payload, correlation_id)
            except Exception as exc:
                self._record_failed_step(saga_id, step_name, "FORWARD", exc)
                self._set_saga_state(saga_id, "COMPENSATING", index, str(exc))
                remaining = [COMPENSATION_STEPS[name] for name in reversed(completed)]
                failed = self._run_compensations(saga_id, correlation_id, payload, remaining)
                if not failed:
                    self._set_saga_state(saga_id, "ROLLED_BACK", index, str(exc))
                return self._get_saga(saga_id)
            completed.append(step_name)
            self._set_saga_state(saga_id, "RUNNING", index + 1, None)

        self._set_saga_state(saga_id, "COMPLETED", len(FORWARD_STEPS), None)
        return self._get_saga(saga_id)

    def resume_failed_compensation(self, saga_id: str) -> SagaExecution:
        with self.session_factory() as session:
            dead_letter = session.get(SagaDeadLetter, saga_id)
            saga = session.get(SagaExecution, saga_id)
            if dead_letter is None or saga is None or saga.status != "COMPENSATION_FAILED":
                raise ValueError(f"Saga {saga_id} has no failed compensation to resume")
            payload = dict(dead_letter.payload_json)
            remaining = list(dead_letter.remaining_compensations_json)
            correlation_id = saga.correlation_id

        self._set_saga_state(saga_id, "COMPENSATING", len(FORWARD_STEPS), None)
        failed = self._run_compensations(saga_id, correlation_id, payload, remaining)
        if not failed:
            with self.session_factory() as session, session.begin():
                session.delete(session.get(SagaDeadLetter, saga_id))
            self._set_saga_state(saga_id, "ROLLED_BACK", len(FORWARD_STEPS), None)
        return self._get_saga(saga_id)

    def _run_compensations(
        self,
        saga_id: str,
        correlation_id: str,
        payload: dict[str, Any],
        remaining: list[str],
    ) -> bool:
        while remaining:
            step_name = remaining[0]
            forward_step = COMPENSATION_FORWARD_STEP[step_name]
            for attempt in range(1, self.retry_policy.max_attempts + 1):
                try:
                    self.steps.execute(saga_id, forward_step, "COMPENSATE", payload, correlation_id)
                    remaining.pop(0)
                    self._update_dead_letter_progress(saga_id, remaining)
                    break
                except Exception as exc:
                    self._record_failed_step(saga_id, step_name, "COMPENSATE", exc)
                    if attempt < self.retry_policy.max_attempts:
                        self.sleeper(self.retry_policy.delay(attempt, self.random_value()))
                        continue
                    self._persist_dead_letter(saga_id, step_name, remaining, payload, exc)
                    return True
        return False

    def _record_failed_step(self, saga_id: str, step_name: str, direction: str, error: Exception) -> None:
        key = f"{saga_id}:{step_name}:{direction}"
        with self.session_factory() as session, session.begin():
            session.add(
                SagaStepLog(
                    saga_id=saga_id,
                    step_name=step_name,
                    direction=direction,
                    status="FAILED_ATTEMPT",
                    idempotency_key=key,
                    result_json={"error": str(error)},
                )
            )

    def _persist_dead_letter(
        self,
        saga_id: str,
        step_name: str,
        remaining: list[str],
        payload: dict[str, Any],
        error: Exception,
    ) -> None:
        with self.session_factory() as session, session.begin():
            saga = session.get(SagaExecution, saga_id)
            if saga is None:
                raise ValueError(f"Saga {saga_id} does not exist")
            dead_letter = session.get(SagaDeadLetter, saga_id)
            if dead_letter is None:
                dead_letter = SagaDeadLetter(
                    saga_id=saga_id,
                    failed_step_index=0,
                    failed_step_name=step_name,
                    traceback_text="",
                    payload_json=payload,
                    remaining_compensations_json=list(remaining),
                )
                session.add(dead_letter)
            dead_letter.failed_step_index = FORWARD_STEPS.index(COMPENSATION_FORWARD_STEP[step_name])
            dead_letter.failed_step_name = step_name
            dead_letter.traceback_text = "".join(traceback.format_exception(error))
            dead_letter.payload_json = payload
            dead_letter.remaining_compensations_json = list(remaining)
            dead_letter.updated_at = utc_now()
            saga.status = "COMPENSATION_FAILED"
            saga.error_reason = str(error)
            session.add(
                OutboxEvent(
                    event_type="SagaInterventionRequired",
                    payload_json={
                        "saga_id": saga_id,
                        "correlation_id": saga.correlation_id,
                        "failed_step": step_name,
                        "priority": "HIGH",
                    },
                    dedupe_key=f"{saga_id}:intervention:{uuid.uuid4()}",
                )
            )

    def _update_dead_letter_progress(self, saga_id: str, remaining: list[str]) -> None:
        with self.session_factory() as session, session.begin():
            dead_letter = session.get(SagaDeadLetter, saga_id)
            if dead_letter is not None:
                dead_letter.remaining_compensations_json = list(remaining)
                dead_letter.failed_step_name = remaining[0] if remaining else ""
                if remaining:
                    dead_letter.failed_step_index = FORWARD_STEPS.index(
                        COMPENSATION_FORWARD_STEP[remaining[0]]
                    )
                dead_letter.updated_at = utc_now()

    def _set_saga_state(self, saga_id: str, status: str, step_index: int, error: str | None) -> None:
        with self.session_factory() as session, session.begin():
            saga = session.get(SagaExecution, saga_id)
            if saga is None:
                raise ValueError(f"Saga {saga_id} does not exist")
            saga.status = status
            saga.current_step_index = step_index
            saga.error_reason = error
            saga.updated_at = utc_now()
            logger.info(
                "Saga state changed",
                extra={"correlation_id": saga.correlation_id, "saga_id": saga_id, "status": status},
            )

    def _get_saga(self, saga_id: str) -> SagaExecution:
        with self.session_factory() as session:
            saga = session.scalar(select(SagaExecution).where(SagaExecution.saga_id == saga_id))
            if saga is None:
                raise ValueError(f"Saga {saga_id} does not exist")
            return saga