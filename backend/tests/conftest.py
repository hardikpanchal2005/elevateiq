import itertools

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core import database
from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.main import app
from backend.app.models.base import Base


_client_hosts = itertools.count(1)
_SECRET_KEY = "test-only-secret-key-with-at-least-32-chars"
_VITE_ORIGIN = "http://localhost:5173"


@pytest.fixture
def client(monkeypatch, request):
    options = getattr(request, "param", {})
    monkeypatch.setenv("SECRET_KEY", _SECRET_KEY)
    monkeypatch.setenv("VITE_DEV_ORIGIN", options.get("origin", _VITE_ORIGIN))
    monkeypatch.setenv("ENVIRONMENT", options.get("environment", "development"))
    get_settings.cache_clear()
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(test_engine)
    test_session = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        session = test_session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(database, "engine", test_engine)
    host = f"192.0.2.{next(_client_hosts)}"
    with TestClient(
        app,
        client=(host, 50000),
        headers={"Origin": _VITE_ORIGIN},
    ) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    Base.metadata.drop_all(test_engine)
    test_engine.dispose()
