from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.router import google as google_router
from app.services.drive import background_sync


def test_callback_schedules_sync(monkeypatch):
    now = datetime.now(UTC)
    account = SimpleNamespace(
        id=7, user_id=3, google_email="a@example.com", created_at=now, updated_at=now
    )
    calls = []

    monkeypatch.setattr(google_router, "connect_google_account", lambda **_: account)
    monkeypatch.setattr(
        google_router, "sync_in_background", lambda *args: calls.append(args)
    )
    app.dependency_overrides[get_db] = lambda: MagicMock()

    try:
        client = TestClient(app)
        client.cookies.set("google_connect_state", "s", path="/google/callback")
        response = client.get("/google/callback", params={"code": "c", "state": "s"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["id"] == 7
    assert calls == [(3, 7)]


def test_background_sync_swallows_errors(monkeypatch):
    db = MagicMock()
    monkeypatch.setattr(background_sync, "SessionLocal", lambda: db)

    def boom(**_):
        raise RuntimeError("drive is down")

    monkeypatch.setattr(background_sync, "sync_google_drive", boom)

    background_sync.sync_in_background(1, 2)  # must not raise

    db.close.assert_called_once()
