from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.core.database import engine
from backend.app.main import app


def test_health_endpoint_returns_ok():
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_responses_include_security_headers():
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["content-security-policy"] == (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )


def test_settings_load_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite:///test.db\nSECRET_KEY=test-only-secret\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.database_url == "sqlite:///test.db"
    assert settings.secret_key.get_secret_value() == "test-only-secret"
    assert "test-only-secret" not in repr(settings.secret_key)


def test_database_engine_uses_sqlite():
    assert engine.dialect.name == "sqlite"
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT 1").scalar_one() == 1
