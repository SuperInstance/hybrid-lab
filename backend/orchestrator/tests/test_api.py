"""
Tests for orchestrator API endpoints.

Run with: pytest tests/test_api.py -v
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from unittest.mock import AsyncMock, patch
from app.main import app
from app.db import get_db
from app.models import Base

# Use in-memory SQLite for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create tables
Base.metadata.create_all(bind=engine)


def override_get_db():
    """Override database dependency for testing."""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_background_planner():
    """Keep the planner background task out of these API tests.

    The approve endpoint enqueues the planner as a FastAPI BackgroundTask,
    and TestClient runs background tasks synchronously before the request
    returns.  Left running, the planner advances the session past
    "approved" (to "completed") before the test can observe the approval
    step, so the assertion depended on whether the planner happened to
    finish first.  The planner itself is covered by the orchestrator
    integration job.
    """
    with patch("app.main.run_planner_for_session", new=AsyncMock()):
        yield


@pytest.fixture(autouse=True)
def reset_db():
    """Reset database before each test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


class TestHealthEndpoint:
    """Test health check endpoint."""

    def test_health_check(self):
        """Test GET /health returns ok status."""
        response = client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert "ok" in data
        assert "database" in data


class TestRootEndpoint:
    """Test root endpoint."""

    def test_root(self):
        """Test GET / returns API info."""
        response = client.get("/")

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "endpoints" in data


class TestActionEndpoint:
    """Test POST /action endpoint."""

    def test_create_action_minimal(self):
        """Test creating an action with minimal required fields."""
        response = client.post("/action", json={"title": "Test task"})

        assert response.status_code == 201
        data = response.json()

        assert "session_id" in data
        assert data["status"] == "created"
        assert "message" in data

    def test_create_action_full(self):
        """Test creating an action with all fields."""
        response = client.post(
            "/action",
            json={
                "title": "Complete test task",
                "description": "This is a detailed description",
                "model_hint": "claude",
                "allowed_files": ["file1.py", "file2.py"],
                "max_patch_size": 50.0,
            },
        )

        assert response.status_code == 201
        data = response.json()

        assert "session_id" in data
        assert data["status"] == "created"

    def test_create_action_empty_title(self):
        """Test that empty title is rejected."""
        response = client.post("/action", json={"title": ""})

        assert response.status_code == 422  # Validation error


class TestGetSessionEndpoint:
    """Test GET /session/{id} endpoint."""

    def test_get_session_success(self):
        """Test getting an existing session."""
        # First create a session
        create_response = client.post("/action", json={"title": "Test session"})

        session_id = create_response.json()["session_id"]

        # Then get it
        response = client.get(f"/session/{session_id}")

        assert response.status_code == 200
        data = response.json()

        assert data["id"] == session_id
        assert data["title"] == "Test session"
        assert data["status"] == "created"
        assert "created_at" in data

    def test_get_session_not_found(self):
        """Test getting a non-existent session."""
        fake_uuid = "00000000-0000-0000-0000-000000000000"
        response = client.get(f"/session/{fake_uuid}")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_get_session_invalid_uuid(self):
        """Test getting a session with invalid UUID."""
        response = client.get("/session/not-a-uuid")

        assert response.status_code == 404


class TestApproveEndpoint:
    """Test POST /session/{id}/approve endpoint."""

    def test_approve_session_success(self):
        """Test approving a session."""
        # Create session
        create_response = client.post("/action", json={"title": "Test approval"})

        session_id = create_response.json()["session_id"]

        # Approve it
        response = client.post(f"/session/{session_id}/approve", json={"approved_by": "test_user"})

        assert response.status_code == 200
        data = response.json()

        assert data["session_id"] == session_id
        assert data["status"] == "approved"
        assert "approved successfully" in data["message"].lower()

        # Verify session is approved
        get_response = client.get(f"/session/{session_id}")
        assert get_response.json()["approved"] is True

    def test_approve_nonexistent_session(self):
        """Test approving a non-existent session."""
        fake_uuid = "00000000-0000-0000-0000-000000000000"
        response = client.post(f"/session/{fake_uuid}/approve", json={"approved_by": "test_user"})

        assert response.status_code == 404


class TestEmitEventEndpoint:
    """Test POST /session/{id}/emit-event helper endpoint."""

    def test_emit_log_event(self):
        """Test emitting a log event."""
        # Create session
        create_response = client.post("/action", json={"title": "Test events"})

        session_id = create_response.json()["session_id"]

        # Emit log event
        response = client.post(
            f"/session/{session_id}/emit-event", params={"event_type": "log", "message": "Test log message"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == session_id


class TestIntegrationFlow:
    """Test complete integration flow."""

    def test_complete_action_flow(self):
        """Test the full flow: create → get → approve."""
        # Step 1: Create action
        create_response = client.post(
            "/action",
            json={"title": "Integration test task", "description": "Complete flow test", "model_hint": "local"},
        )

        assert create_response.status_code == 201
        session_id = create_response.json()["session_id"]

        # Step 2: Get session
        get_response = client.get(f"/session/{session_id}")

        assert get_response.status_code == 200
        session_data = get_response.json()
        assert session_data["status"] == "created"
        assert session_data["approved"] is False

        # Step 3: Approve session
        approve_response = client.post(f"/session/{session_id}/approve", json={"approved_by": "integration_test"})

        assert approve_response.status_code == 200

        # Step 4: Verify final state
        final_response = client.get(f"/session/{session_id}")

        final_data = final_response.json()
        assert final_data["status"] == "approved"
        assert final_data["approved"] is True
