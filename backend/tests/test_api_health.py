import logging

from sqlalchemy.exc import OperationalError

from app.config import settings


def test_root_says_api_is_running(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": f"{settings.app_name} API is running"}


def test_health_ok_when_database_reachable(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_needs_no_login(client):
    # No Authorization header: monitoring tools must be able to call it.
    response = client.get("/api/health", headers={})

    assert response.status_code == 200


def test_health_503_when_database_unreachable(client, db_session, monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connection to db-host:5432 refused"))

    monkeypatch.setattr(db_session, "execute", fail)

    with caplog.at_level(logging.ERROR, logger="app.routers.health"):
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unreachable"}
    # The details are logged on the server, but never sent to the client.
    assert "db-host" not in response.text
    assert any("database connection failed" in record.message for record in caplog.records)


def test_health_only_allows_get(client):
    response = client.post("/api/health")

    assert response.status_code == 405
