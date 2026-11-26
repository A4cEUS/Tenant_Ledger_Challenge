from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import hash_api_key
from app.database import Base, get_db
from app.main import app
from app.models import Account, Firm


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_tenants(db_session: Session) -> dict[str, dict[str, str]]:
    firm_a = Firm(
        name="Firm Alpha",
        api_key_hash=hash_api_key("alpha-rw-key"),
        access_role="read_write",
    )
    firm_a_ro = Firm(
        name="Firm Alpha ReadOnly",
        api_key_hash=hash_api_key("alpha-ro-key"),
        access_role="read_only",
    )
    firm_b = Firm(
        name="Firm Beta",
        api_key_hash=hash_api_key("beta-rw-key"),
        access_role="read_write",
    )
    db_session.add_all([firm_a, firm_a_ro, firm_b])
    db_session.flush()

    db_session.add_all(
        [
            Account(firm_id=firm_a.id, client_ref="ALPHA-1", currency="USD"),
            Account(firm_id=firm_a.id, client_ref="ALPHA-2", currency="USD"),
            Account(firm_id=firm_b.id, client_ref="BETA-1", currency="USD"),
        ]
    )
    db_session.commit()

    return {
        "alpha_rw": {"X-API-Key": "alpha-rw-key"},
        "alpha_ro": {"X-API-Key": "alpha-ro-key"},
        "beta_rw": {"X-API-Key": "beta-rw-key"},
    }

