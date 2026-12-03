from sqlalchemy import func, select
import pytest

from app.sagas.errors import SagaStepError
from app.sagas.models import IdempotencyRecord, NetworkTarget, OutboxEvent, ProbeSlot
from app.sagas.steps import SagaSteps


def test_duplicate_probe_assignment_has_one_mutation_and_event(session_factory):
    steps = SagaSteps(session_factory)
    saga_id = "saga-idempotency"
    payload = {"target_ip": "192.0.2.20", "worker_id": "probe-b"}
    steps.execute(saga_id, "register_node", "FORWARD", payload, "correlation-id")

    first = steps.execute(saga_id, "assign_probe_slot", "FORWARD", payload, "correlation-id")
    second = steps.execute(saga_id, "assign_probe_slot", "FORWARD", payload, "correlation-id")

    assert first == second
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(ProbeSlot)) == 1
        assert session.scalar(
            select(func.count()).select_from(OutboxEvent).where(OutboxEvent.event_type == "ProbeSlotAssigned")
        ) == 1
        assert session.get(IdempotencyRecord, f"{saga_id}:assign_probe_slot:FORWARD").status == "SUCCEEDED"


def test_compensation_of_unexecuted_step_is_an_idempotent_noop(session_factory):
    steps = SagaSteps(session_factory)

    first = steps.execute(
        "saga-noop", "assign_probe_slot", "COMPENSATE", {"target_ip": "192.0.2.21"}, "correlation-noop"
    )
    second = steps.execute(
        "saga-noop", "assign_probe_slot", "COMPENSATE", {"target_ip": "192.0.2.21"}, "correlation-noop"
    )

    assert first["status"] == "NO_OP_COMPENSATED"
    assert second == first
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(ProbeSlot)) == 0
        assert session.scalar(select(func.count()).select_from(OutboxEvent)) == 1


def test_step_failure_rolls_back_idempotency_and_outbox_together(session_factory):
    steps = SagaSteps(session_factory)

    with pytest.raises(SagaStepError):
        steps.execute(
            "saga-invalid", "assign_probe_slot", "FORWARD", {"target_ip": "192.0.2.22"}, "correlation"
        )

    with session_factory() as session:
        assert session.get(IdempotencyRecord, "saga-invalid:assign_probe_slot:FORWARD") is None
        assert session.scalar(select(func.count()).select_from(OutboxEvent)) == 0
        assert session.scalar(select(func.count()).select_from(NetworkTarget)) == 0