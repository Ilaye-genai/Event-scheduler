from fastapi.testclient import TestClient

from app import app


def test_health_endpoint():
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_homepage_is_served():
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert "Make room for" in response.text


def test_static_assets_are_served():
    client = TestClient(app)
    styles = client.get("/static/styles.css")
    script = client.get("/static/app.js")
    assert styles.status_code == 200
    assert "--purple" in styles.text
    assert script.status_code == 200
    assert "consume" in script.text
    live = client.get("/static/live.js")
    assert live.status_code == 200
    assert "displayVenues" in live.text


def test_plan_endpoint_streams_workflow_events(monkeypatch):
    from datetime import timedelta
    from eventmind.config import local_today

    class FakeWorkflow:
        async def astream(self, graph_input, stream_mode):
            assert graph_input["inp"]["event_type"] == "Community meetup"
            assert stream_mode == ["updates", "custom"]
            yield ("updates", {"mastermind": {"events": [{"type": "plan", "summary": "A test plan."}]}})
            yield ("updates", {"finalize": {"events": [{"type": "final", "results": {}}]}})

    monkeypatch.setattr("app.build_workflow", lambda: FakeWorkflow())
    payload = {
        "event_type": "Community meetup",
        "date": (local_today() + timedelta(days=30)).isoformat(),
        "budget": "25000.00",
        "currency": "NGN",
        "guests": 40,
        "event_format": "in_person",
    }
    response = TestClient(app).post("/api/plan", json=payload)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert '"type": "plan"' in response.text
    assert '"type": "final"' in response.text
    assert '"type": "complete"' in response.text



def test_transcribe_requires_groq_api_key(monkeypatch):
    from io import BytesIO

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    response = TestClient(app).post(
        "/api/transcribe",
        files={"audio": ("dictation.wav", BytesIO(b"RIFF" + b"\x00" * 40 + b"WAVE"), "audio/wav")},
    )
    assert response.status_code == 503
    assert "GROQ_API_KEY" in response.json()["detail"]


def test_transcribe_rejects_non_wav_audio(monkeypatch):
    from io import BytesIO

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    response = TestClient(app).post(
        "/api/transcribe",
        files={"audio": ("dictation.wav", BytesIO(b"not a wav file"), "audio/wav")},
    )
    assert response.status_code == 400


def test_venues_endpoint_uses_the_scout_service(monkeypatch):
    async def fake_scout(location, event_type):
        assert location == "Port Harcourt"
        assert event_type == "Conference"
        return {
            "ok": True,
            "query": location,
            "center": {"lat": 4.8, "lon": 7.0, "label": location},
            "radius_m": 3000,
            "venues": [{"name": "Example Hall", "kind": "Event venue", "distance_km": 1.2}],
            "source": "OpenStreetMap contributors",
            "message": "",
        }

    monkeypatch.setattr("app.scout", fake_scout)
    response = TestClient(app).get(
        "/api/venues",
        params={"q": "Port Harcourt", "event_type": "Conference"},
    )
    assert response.status_code == 200
    assert response.json()["venues"][0]["name"] == "Example Hall"
