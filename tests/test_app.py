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


def test_plan_endpoint_streams_workflow_events(monkeypatch):
    from datetime import timedelta
    from eventmind.config import local_today

    class FakeWorkflow:
        async def astream(self, graph_input, stream_mode):
            assert graph_input["inp"]["event_type"] == "Community meetup"
            assert stream_mode == "updates"
            yield {"mastermind": {"events": [{"type": "plan", "summary": "A test plan."}]}}
            yield {"finalize": {"events": [{"type": "final", "results": {}}]}}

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
