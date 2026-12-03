from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from app.sagas.errors import SagaStepError
from app.sagas.models import (
    AlertRule,
    NetworkTarget,
    ProbeSlot,
    SagaDeadLetter,
    SagaExecution,
    SagaStepLog,
)
from app.sagas.orchestrator import RetryPolicy, TargetOnboardingSaga
from app.sagas.steps import SagaSteps


class FailingAlertSteps(SagaSteps):
    def execute(self, saga_id, step_name, direction, payload, correlation_id):
        if step_name == "enable_alert_rule" and direction == "FORWARD":
            raise SagaStepError("simulated alert configuration failure")
        return super().execute(saga_id, step_name, direction, payload, correlation_id)


class FlakyReleaseSteps(FailingAlertSteps):
    def __init__(self, session_factory, failures):
        super().__init__(session_factory)
        self.failures = failures
        self.release_attempts = 0

    def execute(self, saga_id, step_name, direction, payload, correlation_id):
        if step_name == "assign_probe_slot" and direction == "COMPENSATE":
            self.release_attempts += 1
            if self.release_attempts <= self.failures:
                raise SagaStepError("simulated probe database deadlock")
        return super().execute(saga_id, step_name, direction, payload, correlation_id)


def build_saga(session_factory, steps=None):
    return TargetOnboardingSaga(
        session_factory,
        steps=steps,
        retry_policy=RetryPolicy(max_attempts=3, initial_delay=0, max_delay=0, jitter=0),
        sleeper=lambda delay: None,
    )


def test_happy_path_completes_all_provisioning_steps(session_factory):
    saga = build_saga(session_factory).run({"target_ip": "192.0.2.10", "worker_id": "probe-a"})

    assert saga.status == "COMPLETED"
    with session_factory() as session:
        target = session.scalar(select(NetworkTarget).where(NetworkTarget.target_ip == "192.0.2.10"))
        slot = session.scalar(select(ProbeSlot).where(ProbeSlot.target_ip == "192.0.2.10"))
        rule = session.scalar(select(AlertRule).where(AlertRule.target_ip == "192.0.2.10"))
        assert target.status == "ACTIVE"
        assert slot.worker_id == "probe-a"
        assert rule.enabled is True


def test_forward_failure_compensates_completed_steps_in_reverse(session_factory):
    saga = build_saga(session_factory, FailingAlertSteps(session_factory)).run(
        {"target_ip": "192.0.2.11"}
    )

    assert saga.status == "ROLLED_BACK"
    with session_factory() as session:
        target = session.scalar(select(NetworkTarget).where(NetworkTarget.target_ip == "192.0.2.11"))
        slot = session.scalar(select(ProbeSlot).where(ProbeSlot.target_ip == "192.0.2.11"))
        compensations = session.scalars(
            select(SagaStepLog.step_name)
            .where(SagaStepLog.saga_id == saga.saga_id, SagaStepLog.direction == "COMPENSATE")
            .order_by(SagaStepLog.id)
        ).all()
        assert target.status == "DEPROVISIONED"
        assert slot is None
        assert compensations == ["assign_probe_slot", "register_node"]


def test_transient_compensation_failure_retries_then_rolls_back(session_factory):
    steps = FlakyReleaseSteps(session_factory, failures=2)
    saga = build_saga(session_factory, steps).run({"target_ip": "192.0.2.12"})

    assert saga.status == "ROLLED_BACK"
    assert steps.release_attempts == 3


def test_persistent_compensation_failure_can_be_resumed(session_factory):
    steps = FlakyReleaseSteps(session_factory, failures=3)
    runner = build_saga(session_factory, steps)
    saga = runner.run({"target_ip": "192.0.2.13"})

    assert saga.status == "COMPENSATION_FAILED"
    with session_factory() as session:
        dead_letter = session.get(SagaDeadLetter, saga.saga_id)
        assert dead_letter.failed_step_name == "release_probe_slot"
        assert dead_letter.failed_step_index == 1
        assert dead_letter.remaining_compensations_json == ["release_probe_slot", "deactivate_node"]
        assert dead_letter.payload_json["target_ip"] == "192.0.2.13"

    steps.failures = 0
    resumed = runner.resume_failed_compensation(saga.saga_id)

    assert resumed.status == "ROLLED_BACK"
    with session_factory() as session:
        assert session.get(SagaDeadLetter, saga.saga_id) is None
        target = session.scalar(select(NetworkTarget).where(NetworkTarget.target_ip == "192.0.2.13"))
        slot = session.scalar(select(ProbeSlot).where(ProbeSlot.target_ip == "192.0.2.13"))
        assert target.status == "DEPROVISIONED"
        assert slot is None


def test_http_api_runs_and_reads_onboarding_saga():
    client = TestClient(create_app("sqlite:///:memory:"))

    response = client.post("/targets/onboard", json={"target_ip": "192.0.2.14"})

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "COMPLETED"
    assert client.get(f"/sagas/{result['saga_id']}").json()["status"] == "COMPLETED"