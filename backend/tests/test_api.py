import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings, validate_secret_key
from backend.app.core.database import engine
from backend.app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-only-secret-key-with-at-least-32-chars")
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def test_health_endpoint_returns_ok(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_responses_include_security_headers(client):
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "strict-transport-security" not in response.headers
    assert response.headers["permissions-policy"] == (
        "camera=(), microphone=(), geolocation=()"
    )
    assert response.headers["content-security-policy"] == (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
        "form-action 'none'"
    )


def test_frontend_routes_fall_back_to_built_app(client, tmp_path, monkeypatch):
    from backend.app import main

    frontend_dist = tmp_path / "frontend" / "dist"
    frontend_dist.mkdir(parents=True)
    (frontend_dist / "index.html").write_text(
        "<html><div id=\"root\"></div></html>", encoding="utf-8"
    )
    (frontend_dist / "assets").mkdir()
    (frontend_dist / "assets" / "app.js").write_text(
        "console.log('built app')", encoding="utf-8"
    )
    monkeypatch.setattr(main, "FRONTEND_DIST", frontend_dist, raising=False)

    page = client.get("/projects/example/design")
    asset = client.get("/assets/app.js")
    missing_api = client.get("/api/not-a-route")

    assert page.status_code == 200
    assert '<div id="root"></div>' in page.text
    assert page.headers["content-security-policy"].startswith(
        "default-src 'self'"
    )
    assert asset.status_code == 200
    assert asset.text == "console.log('built app')"
    assert missing_api.status_code == 404
    assert missing_api.json() == {"detail": "Not Found"}


def test_hsts_is_enabled_only_in_production(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-only-secret-key-with-at-least-32-chars")
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        with TestClient(app) as production_client:
            response = production_client.get("/api/health")
        assert response.headers["strict-transport-security"] == (
            "max-age=31536000; includeSubDomains"
        )
    finally:
        get_settings.cache_clear()


def test_settings_load_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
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


@pytest.mark.parametrize("secret_key", ["", "a" * 40])
def test_startup_rejects_missing_or_weak_secret_key(secret_key):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_secret_key(Settings(secret_key=secret_key))


def test_application_startup_fails_without_secret_key(monkeypatch):
    monkeypatch.setattr(
        "backend.app.main.get_settings",
        lambda: Settings(secret_key=""),
    )

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        with TestClient(app):
            pass
