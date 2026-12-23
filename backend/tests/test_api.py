import io

from fastapi.testclient import TestClient
from PIL import Image

from framepilot.api.app import create_app
from framepilot.core.coordinator import Coordinator
from framepilot.desktop.fake import FakeDesktop, fake_display
from framepilot.provider.fake import FakeProvider
from framepilot.storage.runs import list_runs


def make_client():
    coordinator = Coordinator(desktop=FakeDesktop(), provider=FakeProvider(), use_fake=True)
    app = create_app(nonce="test-nonce", coordinator=coordinator, use_fake=True)
    return TestClient(app, base_url="http://127.0.0.1"), coordinator


def session(client: TestClient):
    response = client.get("/api/session")
    assert response.status_code == 200
    return response.json()["csrf"]


def test_health_reports_nonce():
    client, _ = make_client()
    body = client.get("/api/health").json()
    assert body["nonce"] == "test-nonce"
    assert body["name"] == "framepilot"


def test_missing_static_file_is_not_served_as_spa():
    client, _ = make_client()
    response = client.get("/sw.js")
    assert response.status_code == 404
    assert "text/html" not in response.headers.get("content-type", "")


def test_state_requires_session():
    client, _ = make_client()
    assert client.get("/api/state").status_code == 401


def test_start_requires_task():
    client, _ = make_client()
    csrf = session(client)
    response = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "1", "name": "start", "payload": {}},
    )
    assert response.status_code == 400


def test_placeholder_is_not_accepted_as_task():
    client, coordinator = make_client()
    csrf = session(client)
    coordinator.runtime.draft["initial_user_message"] = ""
    response = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "2", "name": "start", "payload": {}},
    )
    assert response.status_code == 400
    assert "Initial User Message" in response.json()["detail"]


def test_ui_layout_round_trip_requires_session_and_csrf():
    client, _ = make_client()
    assert client.get("/api/ui-layout").status_code == 401
    csrf = session(client)
    empty = client.get("/api/ui-layout")
    assert empty.status_code == 200
    assert empty.json()["saved"] is False
    denied = client.put("/api/ui-layout", json={"sidebar_width": 400})
    assert denied.status_code == 403
    saved = client.put(
        "/api/ui-layout",
        headers={"x-framepilot-csrf": csrf},
        json={
            "sidebar_width": 400,
            "bottom_extra": 64,
            "details_text_size": 16,
            "system_prompt_height": 150,
            "initial_user_message_height": 140,
            "details_tab": "errors",
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["saved"] is True
    assert body["sidebar_width"] == 400
    assert body["system_prompt_height"] == 150
    assert body["details_tab"] == "errors"
    loaded = client.get("/api/ui-layout").json()
    assert loaded["sidebar_width"] == 400
    assert loaded["initial_user_message_height"] == 140
    assert loaded["details_tab"] == "errors"
    session_body = client.get("/api/session").json()
    assert session_body["ui_layout"]["sidebar_width"] == 400


def test_save_fast_mode_updates_draft_and_preferences():
    client, coordinator = make_client()
    csrf = session(client)
    revision = coordinator.runtime.revision
    response = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "fast-1", "name": "save_preferences", "payload": {"fast_mode": True}, "revision": revision},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["draft"]["fast_mode"] is True
    assert body["applied"]["fast_mode"] is True
    assert body["preferences"]["fast_mode"] is True
    assert body["revision"] == revision + 1


def test_overlapping_commands_with_same_revision_are_rejected():
    client, coordinator = make_client()
    csrf = session(client)
    revision = coordinator.runtime.revision
    first = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "fast-a", "name": "update_draft", "payload": {"fast_mode": True}, "revision": revision},
    )
    second = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "fast-b", "name": "save_preferences", "payload": {"fast_mode": True}, "revision": revision},
    )
    assert first.status_code == 200
    assert second.status_code == 400
    assert second.json()["detail"] == "Stale state revision"


def preview_client():
    desktop = FakeDesktop(
        displays=[
            fake_display(),
            fake_display("DISPLAY2", left=1920, width=800, height=600, primary=False),
        ]
    )
    provider = FakeProvider()
    coordinator = Coordinator(desktop=desktop, provider=provider, use_fake=True)
    app = create_app(nonce="test-nonce", coordinator=coordinator, use_fake=True)
    return TestClient(app, base_url="http://127.0.0.1"), coordinator, desktop, provider


def test_preview_captures_selected_display_at_configured_size():
    client, coordinator, desktop, provider = preview_client()
    csrf = session(client)
    save = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={
            "id": "preview-prefs",
            "name": "save_preferences",
            "payload": {"display_id": "DISPLAY2", "capture": "720p"},
            "revision": coordinator.runtime.revision,
        },
    )
    assert save.status_code == 200
    before = coordinator.snapshot()
    bound = desktop.selected_id
    response = client.post("/api/preview", headers={"x-framepilot-csrf": csrf})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/png")
    image = Image.open(io.BytesIO(response.content))
    assert image.size == (800, 600)
    after = coordinator.snapshot()
    assert after["frames"] == []
    assert after["revision"] == before["revision"]
    assert coordinator.runtime.history == []
    assert list_runs() == []
    assert desktop.selected_id == bound
    assert provider.calls == 0


def test_preview_requires_csrf():
    client, _, _, _ = preview_client()
    session(client)
    response = client.post("/api/preview")
    assert response.status_code == 403


def test_preview_rejected_while_running():
    client, coordinator, _, _ = preview_client()
    csrf = session(client)
    coordinator.runtime.state = "running"
    response = client.post("/api/preview", headers={"x-framepilot-csrf": csrf})
    assert response.status_code == 400
    assert "idle or paused" in response.json()["detail"]
    assert coordinator.runtime.frames == []


def test_resume_captures_fresh_frame_after_preview():
    client, coordinator, desktop, provider = preview_client()
    csrf = session(client)
    saved = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "preview-countdown", "name": "save_preferences", "payload": {"start_countdown_seconds": 30}, "revision": coordinator.runtime.revision},
    )
    assert saved.status_code == 200
    drafted = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "preview-task", "name": "update_draft", "payload": {"initial_user_message": "Collect logs."}, "revision": coordinator.runtime.revision},
    )
    assert drafted.status_code == 200
    started = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "preview-start", "name": "start", "payload": {"controller_id": "tab"}, "revision": coordinator.runtime.revision},
    )
    assert started.status_code == 200
    paused = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "preview-pause", "name": "pause", "payload": {}, "revision": coordinator.runtime.revision},
    )
    assert paused.status_code == 200
    assert coordinator.runtime.state == "paused"
    frames_before = len(coordinator.runtime.frames)
    history_before = list(coordinator.runtime.history)
    captures_before = desktop.frame_counter
    preview = client.post("/api/preview", headers={"x-framepilot-csrf": csrf})
    assert preview.status_code == 200
    assert len(coordinator.runtime.frames) == frames_before
    assert coordinator.runtime.history == history_before
    assert desktop.frame_counter == captures_before + 1
    resumed = client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "preview-resume", "name": "resume", "payload": {}, "revision": coordinator.runtime.revision},
    )
    assert resumed.status_code == 200
    assert len(coordinator.runtime.frames) == frames_before + 1
    assert desktop.frame_counter == captures_before + 2
    client.post(
        "/api/commands",
        headers={"x-framepilot-csrf": csrf},
        json={"id": "preview-stop", "name": "stop", "payload": {}, "revision": coordinator.runtime.revision},
    )


def test_credentials_never_echo_key(monkeypatch):
    client, _ = make_client()
    csrf = session(client)
    stored = {}

    def fake_store(value: str):
        stored["value"] = value
        from framepilot.credentials import KeyStatus

        return KeyStatus(True, "credential_manager")

    monkeypatch.setattr("framepilot.api.app.store_key", fake_store)
    response = client.post("/api/credentials", headers={"x-framepilot-csrf": csrf}, json={"key": "sk-test-secret"})
    assert response.status_code == 200
    assert "sk-test-secret" not in response.text
    assert stored["value"] == "sk-test-secret"
