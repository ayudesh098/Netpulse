from datetime import datetime
from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from app import config
from app.config import get_database_url
from app.db.models import Alert, Device
from app.db import session


def test_database_url_uses_connection_settings(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_HOST", "db.example")
    monkeypatch.setenv("DB_PORT", "3307")
    monkeypatch.setenv("DB_NAME", "devices")
    monkeypatch.setenv("DB_USER", "user")
    monkeypatch.setenv("DB_PASSWORD", "p@ss:/word")

    url = make_url(get_database_url())
    assert url.drivername == "mysql+pymysql"
    assert (url.host, url.port, url.database) == ("db.example", 3307, "devices")
    assert (url.username, url.password) == ("user", "p@ss:/word")


def test_database_url_override(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://user:password@db:3306/custom")
    assert get_database_url() == "mysql+pymysql://user:password@db:3306/custom"


def test_get_db_closes_session(monkeypatch):
    class FakeSession:
        closed = False

        def close(self):
            self.closed = True

    fake_session = FakeSession()
    monkeypatch.setattr(session, "SessionLocal", lambda: fake_session)
    dependency = session.get_db()
    assert next(dependency) is fake_session
    dependency.close()
    assert fake_session.closed


def test_orm_models_compile_for_mysql():
    for model in (Device, Alert):
        assert str(CreateTable(model.__table__).compile(dialect=mysql.dialect()))
    assert Device.__table__.c.device_id.primary_key
    assert Device.__table__.c.device_id.index
    assert Alert.__table__.c.device_id.index
    assert next(iter(Alert.__table__.c.device_id.foreign_keys)).target_fullname == "devices.device_id"


def test_orm_models_persist_and_enforce_constraints():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        session.Base.metadata.create_all(connection)

    with Session(engine) as database:
        device = Device(
            device_id="RTR-101",
            name="Branch Router",
            device_type="router",
            ip_address="192.168.10.1",
            updated_at=datetime(2000, 1, 1),
        )
        database.add(device)
        database.commit()
        assert device.status == "online"
        assert device.created_at is not None
        device.status = "offline"
        database.commit()
        assert device.updated_at > datetime(2000, 1, 1)

        alert = Alert(device_id=device.device_id, message="Device went offline")
        database.add(alert)
        database.commit()
        assert alert.id is not None
        assert alert.timestamp is not None

        database.add(Alert(device_id="missing", message="Missing device"))
        with pytest.raises(IntegrityError):
            database.commit()
        database.rollback()

        database.expunge(device)
        database.add(Device(device_id="RTR-101", name="Duplicate", device_type="router", ip_address="192.168.10.2"))
        with pytest.raises(IntegrityError):
            database.commit()
    engine.dispose()


def test_migration_round_trip(monkeypatch, tmp_path):
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setattr(config, "DATABASE_URL", database_url)
    alembic_config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))

    command.upgrade(alembic_config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        assert {"devices", "alerts", "alembic_version"} <= set(inspect(connection).get_table_names())
        assert compare_metadata(MigrationContext.configure(connection), session.Base.metadata) == []

    command.downgrade(alembic_config, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    engine.dispose()


def test_migration_renders_mysql_sql_with_encoded_password(monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "mysql+pymysql://user:p%40ss@localhost/netpulse")
    output = StringIO()
    alembic_config = Config(
        str(Path(__file__).resolve().parents[1] / "alembic.ini"), output_buffer=output
    )
    command.upgrade(alembic_config, "head", sql=True)
    assert "CREATE TABLE devices" in output.getvalue()
    assert "CREATE TABLE alerts" in output.getvalue()