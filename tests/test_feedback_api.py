"""
Tests for feedback API endpoint.

Tests the POST /api/v1/runs/{run_id}/feedback endpoint for submitting
structured feedback and triggering revisions.
"""

import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.run_store import run_store, RunStatus


@pytest.fixture(autouse=True)
def clear_run_store():
    """Clear run store before each test."""
    run_store.clear_all()
    yield
    run_store.clear_all()


@pytest.fixture(autouse=True)
def mock_celery():
    """Mock Celery to prevent Redis connection attempts in tests."""
    # Mock the Celery availability flag to False
    with patch('backend.app.main.CELERY_AVAILABLE', False):
        yield


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def sample_run():
    """Create a sample completed run for testing."""
    run_id = "run-test123"
    run_store.create_run(
        run_id=run_id,
        task_id="task-123",
        input_data={
            "topic": "AI in healthcare",
            "num_facts": 3,
            "style": "informative"
        }
    )

    # Simulate successful completion
    run_store.update_run_status(
        run_id,
        RunStatus.SUCCESS,
        result={
            "draft": "AI is revolutionizing healthcare...",
            "facts": [
                "AI can diagnose diseases faster",
                "Machine learning improves treatment",
                "AI reduces medical errors"
            ],
            "logs": ["Researcher started", "Writer completed"]
        }
    )

    return run_id


class TestFeedbackSubmission:
    """Test basic feedback submission."""

    def test_submit_feedback_without_revision(self, client, sample_run):
        """Test submitting feedback without requesting revision."""
        feedback = {
            "rating": 4,
            "comments": "Good article but could use more examples",
            "issues": ["Needs more concrete examples"],
            "suggestions": ["Add case studies"],
            "revision_requested": False
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)

        assert response.status_code == 200
        data = response.json()
        assert data["run_id"] == sample_run
        assert data["feedback_added"] is True
        assert data["revision_run_id"] is None
        assert "successfully" in data["message"].lower()

    def test_submit_feedback_with_revision(self, client, sample_run):
        """Test submitting feedback with revision request."""
        feedback = {
            "rating": 3,
            "comments": "Needs significant improvement",
            "issues": ["Too brief", "Missing examples"],
            "suggestions": ["Expand content", "Add more detail"],
            "revision_requested": True,
            "revision_instructions": "Please expand with more examples and details"
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)

        assert response.status_code == 200
        data = response.json()
        assert data["run_id"] == sample_run
        assert data["feedback_added"] is True
        assert data["revision_run_id"] is not None
        assert data["revision_run_id"].startswith("run-")
        assert "revision" in data["message"].lower()

    def test_feedback_stored_in_run(self, client, sample_run):
        """Test that feedback is properly stored in run metadata."""
        feedback = {
            "rating": 5,
            "comments": "Excellent work!",
            "issues": [],
            "suggestions": [],
            "revision_requested": False
        }

        client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)

        # Get run and check feedback
        run = run_store.get_run(sample_run)
        assert "feedback" in run
        assert len(run["feedback"]) == 1
        assert run["feedback"][0]["rating"] == 5
        assert run["feedback"][0]["comments"] == "Excellent work!"
        assert "timestamp" in run["feedback"][0]

    def test_multiple_feedback_entries(self, client, sample_run):
        """Test that multiple feedback entries can be added."""
        # First feedback
        feedback1 = {
            "rating": 3,
            "comments": "Needs work",
            "revision_requested": False
        }
        client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback1)

        # Second feedback
        feedback2 = {
            "rating": 4,
            "comments": "Much better!",
            "revision_requested": False
        }
        client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback2)

        # Check both stored
        run = run_store.get_run(sample_run)
        assert len(run["feedback"]) == 2
        assert run["feedback"][0]["rating"] == 3
        assert run["feedback"][1]["rating"] == 4


class TestFeedbackValidation:
    """Test feedback input validation."""

    def test_rating_validation_min(self, client, sample_run):
        """Test rating cannot be less than 1."""
        feedback = {
            "rating": 0,
            "revision_requested": False
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        assert response.status_code == 422  # Validation error

    def test_rating_validation_max(self, client, sample_run):
        """Test rating cannot be more than 5."""
        feedback = {
            "rating": 6,
            "revision_requested": False
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        assert response.status_code == 422  # Validation error

    def test_minimal_feedback(self, client, sample_run):
        """Test submitting minimal feedback (only revision_requested)."""
        feedback = {
            "revision_requested": False
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        assert response.status_code == 200

    def test_feedback_with_optional_fields(self, client, sample_run):
        """Test that all optional fields work."""
        feedback = {
            "rating": 4,
            "comments": "Good overall",
            "issues": ["Issue 1", "Issue 2"],
            "suggestions": ["Suggestion 1", "Suggestion 2"],
            "revision_requested": False
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        assert response.status_code == 200


class TestFeedbackErrorCases:
    """Test error cases for feedback endpoint."""

    def test_feedback_on_nonexistent_run(self, client):
        """Test submitting feedback for non-existent run."""
        feedback = {
            "rating": 4,
            "revision_requested": False
        }

        response = client.post("/api/v1/runs/nonexistent/feedback", json=feedback)
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_feedback_on_pending_run(self, client):
        """Test that feedback cannot be submitted on pending runs."""
        run_id = "run-pending"
        run_store.create_run(
            run_id=run_id,
            task_id="task-pending",
            input_data={"topic": "test"}
        )

        feedback = {
            "rating": 4,
            "revision_requested": False
        }

        response = client.post(f"/api/v1/runs/{run_id}/feedback", json=feedback)
        assert response.status_code == 400
        assert "successfully completed" in response.json()["detail"].lower()

    def test_feedback_on_failed_run(self, client):
        """Test that feedback cannot be submitted on failed runs."""
        run_id = "run-failed"
        run_store.create_run(
            run_id=run_id,
            task_id="task-failed",
            input_data={"topic": "test"}
        )
        run_store.update_run_status(run_id, RunStatus.FAILURE, error="Test error")

        feedback = {
            "rating": 4,
            "revision_requested": False
        }

        response = client.post(f"/api/v1/runs/{run_id}/feedback", json=feedback)
        assert response.status_code == 400


class TestRevisionCreation:
    """Test revision run creation."""

    def test_revision_creates_new_run(self, client, sample_run):
        """Test that revision creates a new run."""
        original_runs = run_store.list_runs()
        original_count = len(original_runs)

        feedback = {
            "rating": 3,
            "revision_requested": True,
            "revision_instructions": "Please improve"
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        revision_run_id = response.json()["revision_run_id"]

        # Check new run was created
        new_runs = run_store.list_runs()
        assert len(new_runs) == original_count + 1

        # Check revision run exists
        revision_run = run_store.get_run(revision_run_id)
        assert revision_run is not None
        assert revision_run["parent_run_id"] == sample_run

    def test_revision_linked_to_parent(self, client, sample_run):
        """Test that revision is linked to parent run."""
        feedback = {
            "revision_requested": True,
            "revision_instructions": "Expand the content"
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        revision_run_id = response.json()["revision_run_id"]

        # Check parent run has revision linked
        parent_run = run_store.get_run(sample_run)
        assert revision_run_id in parent_run["revisions"]

    def test_revision_includes_feedback_in_input(self, client, sample_run):
        """Test that revision run input includes feedback context."""
        feedback = {
            "rating": 3,
            "comments": "Needs more detail",
            "revision_requested": True,
            "revision_instructions": "Add more examples"
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        revision_run_id = response.json()["revision_run_id"]

        # Check revision run has modified input
        revision_run = run_store.get_run(revision_run_id)
        assert "Revision:" in revision_run["input"]["topic"]
        assert "Add more examples" in revision_run["input"]["topic"]

    def test_multiple_revisions(self, client, sample_run):
        """Test that multiple revisions can be requested."""
        # First revision
        feedback1 = {
            "revision_requested": True,
            "revision_instructions": "First revision"
        }
        response1 = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback1)
        revision1_id = response1.json()["revision_run_id"]

        # Second revision
        feedback2 = {
            "revision_requested": True,
            "revision_instructions": "Second revision"
        }
        response2 = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback2)
        revision2_id = response2.json()["revision_run_id"]

        # Check both revisions linked
        parent_run = run_store.get_run(sample_run)
        assert len(parent_run["revisions"]) == 2
        assert revision1_id in parent_run["revisions"]
        assert revision2_id in parent_run["revisions"]


class TestRunStatusWithFeedback:
    """Test run status endpoint includes feedback."""

    def test_get_run_includes_feedback(self, client, sample_run):
        """Test that GET /runs/{id} includes feedback data."""
        # Add feedback
        feedback = {
            "rating": 5,
            "comments": "Great work!",
            "revision_requested": False
        }
        client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)

        # Get run status
        response = client.get(f"/api/v1/runs/{sample_run}")
        assert response.status_code == 200

        data = response.json()
        assert "feedback" in data
        assert len(data["feedback"]) == 1
        assert data["feedback"][0]["rating"] == 5

    def test_get_run_includes_revisions(self, client, sample_run):
        """Test that GET /runs/{id} includes revision links."""
        # Request revision
        feedback = {
            "revision_requested": True,
            "revision_instructions": "Improve content"
        }
        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        revision_id = response.json()["revision_run_id"]

        # Get run status
        response = client.get(f"/api/v1/runs/{sample_run}")
        assert response.status_code == 200

        data = response.json()
        assert "revisions" in data
        assert len(data["revisions"]) == 1
        assert revision_id in data["revisions"]

    def test_revision_run_has_parent_id(self, client, sample_run):
        """Test that revision run includes parent_run_id."""
        # Request revision
        feedback = {
            "revision_requested": True,
            "revision_instructions": "Improve"
        }
        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        revision_id = response.json()["revision_run_id"]

        # Get revision run status
        response = client.get(f"/api/v1/runs/{revision_id}")
        assert response.status_code == 200

        data = response.json()
        assert data["parent_run_id"] == sample_run


class TestFeedbackIntegration:
    """Test end-to-end feedback workflows."""

    def test_feedback_revision_feedback_cycle(self, client, sample_run):
        """Test complete feedback → revision → feedback cycle."""
        # Submit initial feedback with revision
        feedback1 = {
            "rating": 3,
            "comments": "Needs improvement",
            "revision_requested": True,
            "revision_instructions": "Add more examples"
        }
        response1 = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback1)
        revision_id = response1.json()["revision_run_id"]

        # Simulate revision completion
        run_store.update_run_status(
            revision_id,
            RunStatus.SUCCESS,
            result={
                "draft": "Improved content with more examples...",
                "facts": ["Fact 1", "Fact 2"],
                "logs": []
            }
        )

        # Submit feedback on revision
        feedback2 = {
            "rating": 5,
            "comments": "Much better!",
            "revision_requested": False
        }
        response2 = client.post(f"/api/v1/runs/{revision_id}/feedback", json=feedback2)
        assert response2.status_code == 200

        # Check both runs have feedback
        original_run = run_store.get_run(sample_run)
        revision_run = run_store.get_run(revision_id)
        assert len(original_run["feedback"]) == 1
        assert len(revision_run["feedback"]) == 1

    def test_feedback_without_revision_instructions(self, client, sample_run):
        """Test revision request without explicit instructions."""
        feedback = {
            "rating": 2,
            "comments": "Not good enough",
            "revision_requested": True
            # No revision_instructions provided
        }

        response = client.post(f"/api/v1/runs/{sample_run}/feedback", json=feedback)
        assert response.status_code == 200
        assert response.json()["revision_run_id"] is not None
