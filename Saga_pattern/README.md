# NetPulse Saga Lab

A runnable reference project for four distributed-workflow patterns: orchestrated target onboarding, transactional idempotency and outbox writes, event-driven alert choreography, and dead-letter compensation recovery.

## Run It

Requires Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
pytest tests/sagas -v
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`; OpenAPI docs are at `/docs`.

```bash
curl -X POST http://127.0.0.1:8000/targets/onboard \
  -H 'content-type: application/json' \
  -d '{"target_ip":"192.0.2.40","worker_id":"probe-west-1"}'
```

Set `DATABASE_URL` to use another SQLAlchemy database. For MySQL, install the included PyMySQL driver and use a URL such as `mysql+pymysql://user:password@localhost:3306/netpulse`. Tests use isolated in-memory SQLite databases and do not require a MySQL server.

## Lab Map

- **Lab 01:** `app/sagas/orchestrator.py` coordinates three independently committed steps. A forward failure compensates completed steps in LIFO order; nodes are deprovisioned rather than deleted.
- **Lab 02:** `app/sagas/steps.py` checks deterministic `{saga_id}:{step_name}:{direction}` keys. The business change, idempotency result, step log, and corresponding outbox event share one database transaction. A repeated successful action returns its stored result.
- **Lab 03:** `app/sagas/choreography.py` defines typed event envelopes and a synchronous, replaceable event-bus interface. Notification failures emit `EscalationFailed`; the incident subscriber marks the incident `ESCALATION_UNDELIVERED`. Event IDs prevent duplicate local delivery, while correlation and causation IDs link the chain.
- **Lab 04:** The orchestrator retries failed compensations with bounded exponential backoff and jitter. Exhausted retries persist the failed step, traceback, payload, and remaining compensation order in `SagaDeadLetter`, and write a high-priority `SagaInterventionRequired` outbox event. `resume_failed_compensation(saga_id)` continues recovery.

## HTTP API

- `POST /targets/onboard` starts onboarding and returns the terminal Saga state.
- `GET /sagas/{saga_id}` reads persisted execution state.
- `POST /sagas/{saga_id}/resume-compensation` resumes a dead-lettered compensation.

The default database is `./netpulse.db`. The app creates tables with SQLAlchemy metadata for lab convenience; production deployments should use versioned migrations. The outbox is written atomically, but polling/publishing rows to Kafka or RabbitMQ is an integration boundary and is intentionally not simulated by the in-process choreography bus.

## Tests

```bash
pytest tests/sagas/test_onboarding_saga.py -v
pytest tests/sagas/test_idempotency.py -v
pytest tests/sagas/test_choreography.py -v
```