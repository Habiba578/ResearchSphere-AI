
"""API tests using injected fake research dependencies."""

import pytest
from fastapi.testclient import TestClient

from research_system.api import create_app


@pytest.fixture()
def client(service, monkeypatch):
    """Create an API client with authentication disabled for API workflow tests."""
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "false")
    app = create_app(service)
    return TestClient(app)


def test_health_endpoint(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["service"] == "LangGraph Research API"


def test_start_research_pauses_for_tool_approval(client):
    response = client.post(
        "/api/research",
        json={"topic": "AI in education"},
    )

    assert response.status_code == 200

    data = response.json()
    assert data["thread_id"]
    assert data["pending_interrupt"]["type"] == "tool_approval"
    assert data["waiting_for_review"] is True
    assert data["state"]["tool_approval_status"] == "pending"


def test_approve_tools_then_approve_draft(client):
    started = client.post(
        "/api/research",
        json={"topic": "AI in education"},
    )
    assert started.status_code == 200

    thread_id = started.json()["thread_id"]

    # First approval: allow research tools to execute.
    tool_approval = client.post(
        f"/api/research/{thread_id}/resume",
        json={"decision": "approve"},
    )

    assert tool_approval.status_code == 200
    draft_data = tool_approval.json()
    assert draft_data["pending_interrupt"]["type"] == "human_review"
    assert draft_data["state"]["draft_report"]

    # Second approval: approve the generated draft.
    final_approval = client.post(
        f"/api/research/{thread_id}/resume",
        json={"decision": "approve"},
    )

    assert final_approval.status_code == 200
    final_data = final_approval.json()
    assert final_data["state"]["status"] == "completed"
    assert final_data["state"]["final_report"]
    assert final_data["waiting_for_review"] is False


def test_reject_tool_approval(client):
    started = client.post(
        "/api/research",
        json={"topic": "AI in education"},
    )
    assert started.status_code == 200

    thread_id = started.json()["thread_id"]

    rejected = client.post(
        f"/api/research/{thread_id}/resume",
        json={
            "decision": "reject",
            "feedback": "Do not run these research tools.",
        },
    )

    assert rejected.status_code == 200

    state = rejected.json()["state"]
    assert state["tool_approval_status"] == "rejected"
    assert state["status"] == "stopped_by_reviewer"
    assert state["final_report"]
    assert rejected.json()["pending_interrupt"] is None


def test_draft_rejection_requires_feedback(client):
    started = client.post(
        "/api/research",
        json={"topic": "AI in education"},
    )
    thread_id = started.json()["thread_id"]

    approved_tools = client.post(
        f"/api/research/{thread_id}/resume",
        json={"decision": "approve"},
    )
    assert approved_tools.status_code == 200
    assert approved_tools.json()["pending_interrupt"]["type"] == "human_review"

    rejected = client.post(
        f"/api/research/{thread_id}/resume",
        json={"decision": "reject"},
    )

    assert rejected.status_code == 422
    assert "Feedback is required" in rejected.json()["detail"]


def test_get_research_by_thread_id(client):
    started = client.post(
        "/api/research",
        json={"topic": "Quantum computing"},
    )
    assert started.status_code == 200

    thread_id = started.json()["thread_id"]

    response = client.get(f"/api/research/{thread_id}")

    assert response.status_code == 200
    assert response.json()["thread_id"] == thread_id
    assert response.json()["state"]["topic"] == "Quantum computing"
    assert response.json()["waiting_for_review"] is True
    assert response.json()["pending_interrupt"]["type"] == "tool_approval"


def test_history_endpoint(client):
    started = client.post(
        "/api/research",
        json={"topic": "AI in education"},
    )
    assert started.status_code == 200

    response = client.get("/api/history")

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["thread_id"] == started.json()["thread_id"]


def test_unknown_research_returns_404(client):
    response = client.get("/api/research/unknown-thread-id")

    assert response.status_code == 404


def test_pdf_download_after_final_approval(client):
    started = client.post(
        "/api/research",
        json={"topic": "AI in education"},
    )
    assert started.status_code == 200
    thread_id = started.json()["thread_id"]

    first_approval = client.post(
        f"/api/research/{thread_id}/resume",
        json={"decision": "approve"},
    )
    assert first_approval.status_code == 200

    final_approval = client.post(
        f"/api/research/{thread_id}/resume",
        json={"decision": "approve"},
    )
    assert final_approval.status_code == 200

    pdf = client.get(f"/api/research/{thread_id}/report.pdf")

    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
