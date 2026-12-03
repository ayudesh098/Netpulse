import pytest

from app.sagas.database import build_engine, build_session_factory, initialize_database


@pytest.fixture
def session_factory():
    engine = build_engine("sqlite:///:memory:")
    initialize_database(engine)
    yield build_session_factory(engine)
    engine.dispose()