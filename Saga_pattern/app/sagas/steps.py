"""Transactional forward and compensating actions for target onboarding."""

import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.sagas.errors import SagaStepError
from app.sagas.models import (
    AlertRule,
    IdempotencyRecord,
    NetworkTarget,
    OutboxEvent,
    ProbeSlot,
    SagaStepLog,
)

logger = logging.getLogger(__name__)


class SagaSteps:
    """Execute each business action in its own local database transaction."""

    def __init__(self, session_factory: Callable[[], Any]) -> None:
        self.session_factory = session_factory
        self.handlers = {
            ("register_node", "FORWARD"): self._register_node,
            ("assign_probe_slot", "FORWARD"): self._assign_probe_slot,
            ("enable_alert_rule", "FORWARD"): self._enable_alert_rule,
            ("enable_alert_rule", "COMPENSATE"): self._disable_alert_rule,
            ("assign_probe_slot", "COMPENSATE"): self._release_probe_slot,
            ("register_node", "COMPENSATE"): self._deactivate_node,
        }

    def execute(
        self,
        saga_id: str,
        step_name: str,
        direction: str,
        payload: dict[str, Any],
        correlation_id: str,
    ) -> dict[str, Any]:
        key = f"{saga_id}:{step_name}:{direction}"
        handler = self.handlers.get((step_name, direction))
        if handler is None:
            raise SagaStepError(f"Unsupported Saga action: {step_name} {direction}")

        try:
            with self.session_factory() as session, session.begin():
                previous = session.get(IdempotencyRecord, key)
                if previous is not None and previous.status in {"SUCCEEDED", "NO_OP_COMPENSATED"}:
                    return previous.result_json or {"status": previous.status}

                record = previous or IdempotencyRecord(idempotency_key=key, status="IN_PROGRESS")
                if previous is None:
                    session.add(record)
                    session.flush()

                result, event_type = handler(session, payload)
                result.setdefault("status", "SUCCEEDED")
                record.status = result["status"]
                record.result_json = result
                session.add(
                    SagaStepLog(
                        saga_id=saga_id,
                        step_name=step_name,
                        direction=direction,
                        status=result["status"],
                        idempotency_key=key,
                        result_json=result,
                    )
                )
                session.add(
                    OutboxEvent(
                        event_type=event_type,
                        payload_json={
                            "saga_id": saga_id,
                            "correlation_id": correlation_id,
                            "step_name": step_name,
                            "direction": direction,
                            **result,
                        },
                        dedupe_key=key,
                    )
                )
                logger.info(
                    "Saga step committed",
                    extra={"correlation_id": correlation_id, "saga_id": saga_id, "step_name": step_name},
                )
                return result
        except SagaStepError:
            raise
        except IntegrityError as exc:
            with self.session_factory() as session:
                previous = session.get(IdempotencyRecord, key)
                if previous is not None and previous.status in {"SUCCEEDED", "NO_OP_COMPENSATED"}:
                    return previous.result_json or {"status": previous.status}
            raise SagaStepError(f"{step_name} {direction.lower()} failed: {exc}") from exc
        except Exception as exc:
            raise SagaStepError(f"{step_name} {direction.lower()} failed: {exc}") from exc

    @staticmethod
    def _register_node(session: Any, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        target_ip = payload["target_ip"]
        target = session.scalar(select(NetworkTarget).where(NetworkTarget.target_ip == target_ip))
        if target is None:
            session.add(NetworkTarget(target_ip=target_ip, status="PROVISIONING"))
        elif target.status == "DEPROVISIONED":
            target.status = "PROVISIONING"
        return {"target_ip": target_ip, "target_status": "PROVISIONING"}, "NodeRegistered"

    @staticmethod
    def _assign_probe_slot(session: Any, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        target_ip = payload["target_ip"]
        target = session.scalar(select(NetworkTarget).where(NetworkTarget.target_ip == target_ip))
        if target is None or target.status not in {"PROVISIONING", "ACTIVE"}:
            raise SagaStepError(f"Target {target_ip} is not registered")
        slot = session.scalar(select(ProbeSlot).where(ProbeSlot.target_ip == target_ip))
        if slot is None:
            slot = ProbeSlot(target_ip=target_ip, worker_id=payload.get("worker_id", "worker-default"))
            session.add(slot)
        return {"target_ip": target_ip, "worker_id": slot.worker_id}, "ProbeSlotAssigned"

    @staticmethod
    def _enable_alert_rule(session: Any, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        target_ip = payload["target_ip"]
        target = session.scalar(select(NetworkTarget).where(NetworkTarget.target_ip == target_ip))
        if target is None:
            raise SagaStepError(f"Target {target_ip} is not registered")
        rule = session.scalar(select(AlertRule).where(AlertRule.target_ip == target_ip))
        if rule is None:
            session.add(AlertRule(target_ip=target_ip, enabled=True))
        else:
            rule.enabled = True
        target.status = "ACTIVE"
        return {"target_ip": target_ip, "alert_enabled": True, "target_status": "ACTIVE"}, "AlertRuleEnabled"

    @staticmethod
    def _disable_alert_rule(session: Any, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        target_ip = payload["target_ip"]
        rule = session.scalar(select(AlertRule).where(AlertRule.target_ip == target_ip))
        if rule is None or not rule.enabled:
            return {"target_ip": target_ip, "status": "NO_OP_COMPENSATED"}, "StepCompensated"
        rule.enabled = False
        return {"target_ip": target_ip, "alert_enabled": False}, "StepCompensated"

    @staticmethod
    def _release_probe_slot(session: Any, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        target_ip = payload["target_ip"]
        slot = session.scalar(select(ProbeSlot).where(ProbeSlot.target_ip == target_ip))
        if slot is None:
            return {"target_ip": target_ip, "status": "NO_OP_COMPENSATED"}, "StepCompensated"
        session.delete(slot)
        return {"target_ip": target_ip, "slot_released": True}, "StepCompensated"

    @staticmethod
    def _deactivate_node(session: Any, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        target_ip = payload["target_ip"]
        target = session.scalar(select(NetworkTarget).where(NetworkTarget.target_ip == target_ip))
        if target is None or target.status == "DEPROVISIONED":
            return {"target_ip": target_ip, "status": "NO_OP_COMPENSATED"}, "StepCompensated"
        target.status = "DEPROVISIONED"
        return {"target_ip": target_ip, "target_status": "DEPROVISIONED"}, "StepCompensated"