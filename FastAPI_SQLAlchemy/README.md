# NetPulse FastAPI + SQLAlchemy Lab

An async FastAPI example using SQLAlchemy 2.0, Pydantic v2, and either local SQLite or MySQL. SQLite is the default, so the app and tests can run without provisioning a database.

## Setup

Create and activate a virtual environment, then install the application and test dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install fastapi "uvicorn[standard]" "sqlalchemy[asyncio]" aiomysql aiosqlite cryptography pytest pytest-asyncio httpx
```

For MySQL 8 with Docker:

```bash
docker run -d \
  --name netpulse-mysql \
  -e MYSQL_ROOT_PASSWORD=rootpass \
  -e MYSQL_DATABASE=netpulse_db \
  -e MYSQL_USER=netpulse_user \
  -e MYSQL_PASSWORD=netpulse_pass \
  -p 3306:3306 \
  mysql:8.0 --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci

docker exec -it netpulse-mysql mysqladmin ping -h localhost -u root -prootpass
```

For an existing local MySQL server, create the database and application user:

```bash
mysql -u root -p -e "
  CREATE DATABASE IF NOT EXISTS netpulse_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
  CREATE USER IF NOT EXISTS 'netpulse_user'@'localhost' IDENTIFIED BY 'netpulse_pass';
  GRANT ALL PRIVILEGES ON netpulse_db.* TO 'netpulse_user'@'localhost';
  FLUSH PRIVILEGES;
"
```

Set `DATABASE_URL` to use MySQL; omit it to use `./netpulse_lab.db` with SQLite. These credentials are for local learning only.

```bash
export DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_db?charset=utf8mb4"
```

Supported URL forms include:

| Mode | URL driver |
| --- | --- |
| Async MySQL | `mysql+aiomysql://user:pass@localhost:3306/netpulse_db?charset=utf8mb4` |
| Async MySQL, alternative driver | `mysql+asyncmy://user:pass@localhost:3306/netpulse_db?charset=utf8mb4` |
| Sync MySQL, for sync SQLAlchemy applications | `mysql+pymysql://user:pass@localhost:3306/netpulse_db?charset=utf8mb4` |

Install `asyncmy` or `pymysql` if choosing one of those alternate drivers. For MySQL 8 authentication, `cryptography` is installed above for `aiomysql`.

Optional MySQL connectivity check:

```bash
python - <<'PY'
import asyncio
import os
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def check():
  engine = create_async_engine(os.environ["DATABASE_URL"])
  async with engine.connect() as connection:
    version = (await connection.execute(text("SELECT VERSION()"))).scalar()
    print("MySQL connected:", version)
  await engine.dispose()

asyncio.run(check())
PY
```

Start the app (tables are created during FastAPI startup):

```bash
uvicorn fastapi_sqlalchemy_lab:app --host 127.0.0.1 --port 8000 --reload
```

## SQLAlchemy 2.0 Reference

Use explicit SQL expressions with async sessions. `flush()` assigns a generated primary key without committing the transaction:

```python
async with db.begin():
    node = DeviceNode(hostname="core-rtr-01", ip_address="10.10.1.1")
    db.add(node)
    await db.flush()
    db.add(AlertEvent(device_id=node.id, severity="INFO", message="Onboarded"))
```

Read a row by primary key or filter, and eagerly load relationships before response serialization:

```python
node = await db.get(DeviceNode, node_id)
node = (await db.execute(
    select(DeviceNode).where(DeviceNode.hostname == "core-rtr-01")
)).scalar_one_or_none()

stmt = (
    select(DeviceNode)
    .options(selectinload(DeviceNode.alerts))
    .where(DeviceNode.status == "ACTIVE")
    .order_by(DeviceNode.id.desc())
    .offset(0)
    .limit(50)
)
nodes = (await db.execute(stmt)).scalars().all()
```

Atomic SQL-expression update/delete examples (these are reference statements, not HTTP endpoints in this lab):

```python
from sqlalchemy import delete, update

async with db.begin():
    await db.execute(
        update(DeviceNode)
        .where(DeviceNode.id == node_id)
        .values(status="MAINTENANCE")
    )

async with db.begin():
    await db.execute(delete(DeviceNode).where(DeviceNode.id == node_id))
```

## API Walkthrough

The app exposes `POST /devices`, `GET /devices`, and `PATCH /devices/{device_id}/status`. The POST creates a device and initial INFO alert atomically; duplicate hostnames return 409. PATCH changes status and adds a WARNING alert in one transaction. Unknown device IDs return 404.

```bash
# Create a device (201, including the initial alert)
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'

# Repeat the POST to the same hostname to receive 409 Conflict
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'

# Change device 1's status and append an alert
curl -X PATCH "http://127.0.0.1:8000/devices/1/status?new_status=MAINTENANCE"

# List devices and their alerts
curl http://127.0.0.1:8000/devices
```

`selectinload(DeviceNode.alerts)` loads child alerts before Pydantic serialization, avoiding async lazy-load errors and N+1 queries.

## Tests

Run the integration suite against isolated SQLite:

```bash
pytest test_fastapi_sqlalchemy.py -v
```

To run against MySQL, provision a separate test database. The fixture drops and recreates its tables, so never point `TEST_DATABASE_URL` at production or a database containing data you need.

```bash
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS netpulse_test_db CHARACTER SET utf8mb4; GRANT ALL PRIVILEGES ON netpulse_test_db.* TO 'netpulse_user'@'localhost';"
export TEST_DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_test_db?charset=utf8mb4"
pytest test_fastapi_sqlalchemy.py -v
```

## Troubleshooting

| Symptom | Likely cause and remedy |
| --- | --- |
| `MissingGreenlet` while serializing | A relationship or expired field is being lazy-loaded. Keep `expire_on_commit=False` and eagerly load relationships with `selectinload`. |
| MySQL reports “server has gone away” | An idle pooled connection expired. The MySQL engine enables `pool_pre_ping=True` and `pool_recycle=1800`. |
| `cryptography` required for authentication | Install `cryptography` in the active environment for MySQL 8 `caching_sha2_password` authentication. |
| MySQL DDL rejects a string column | Give each SQLAlchemy `String` an explicit length. |

Experiments: set `expire_on_commit=True` and observe post-commit attribute access; remove `selectinload` from a response query and observe why async response serialization needs eagerly loaded relationships.