"""Pytest fixtures providing isolated test database and FastAPI TestClient."""

import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-for-fintrackk-pytest-suite-only"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.session import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.audit_service import ensure_system_categories  # noqa: E402
from app.services.categorizer_service import categorizer_service  # noqa: E402


@pytest.fixture()
def test_db_engine(tmp_path):
    db_file = tmp_path / "test_fintrackk.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(test_db_engine):
    TestingSessionLocal = sessionmaker(bind=test_db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = TestingSessionLocal()
    ensure_system_categories(db)
    categorizer_service.sync_model_version(db)
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(test_db_engine):
    TestingSessionLocal = sessionmaker(bind=test_db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = TestingSessionLocal()
    ensure_system_categories(db)
    categorizer_service.sync_model_version(db)
    db.close()

    app = create_app()

    def _override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def register_user(client: TestClient, email: str, password: str = "StrongPass@123", name: str = "Test User") -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": password, "default_currency": "INR"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
