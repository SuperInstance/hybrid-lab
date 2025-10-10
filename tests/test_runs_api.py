"""
Tests for the runs API endpoints (POST /runs, GET /runs/{id}).

Tests the full enqueue → status flow including:
- Creating runs via POST /api/v1/runs
- Checking run status via GET /api/v1/runs/{run_id}
- Listing runs via GET /api/v1/runs
- Getting run results
- Deleting runs
"""

import pytest
import time
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.run_store import run_store, RunStatus


client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_run_store():
    """Clean the run store before each test."""
    run_store.clear_all()
    yield
    run_store.clear_all()


class TestRunStoreBasics:
    """Test the run store functionality."""

    def test_create_run(self):
        """Test creating a run in the store."""
        run_data = run_store.create_run(
            run_id="test-run-1",
            task_id="task-123",
            input_data={"topic": "test"}
        )

        assert run_data["run_id"] == "test-run-1"
        assert run_data["task_id"] == "task-123"
        assert run_data["status"] == RunStatus.PENDING
        assert run_data["input"] == {"topic": "test"}

    def test_get_run(self):
        """Test retrieving a run."""
        run_store.create_run("test-run-1", "task-123", {"topic": "test"})
        run = run_store.get_run("test-run-1")

        assert run is not None
        assert run["run_id"] == "test-run-1"

    def test_get_nonexistent_run(self):
        """Test retrieving a non-existent run."""
        run = run_store.get_run("nonexistent")
        assert run is None

    def test_update_run_status(self):
        """Test updating run status."""
        run_store.create_run("test-run-1", "task-123", {"topic": "test"})

        success = run_store.update_run_status(
            "test-run-1",
            RunStatus.SUCCESS,
            result={"draft": "test story"}
        )

        assert success is True
        run = run_store.get_run("test-run-1")
        assert run["status"] == RunStatus.SUCCESS
        assert run["result"]["draft"] == "test story"

    def test_list_runs(self):
        """Test listing runs."""
        run_store.create_run("run-1", "task-1", {"topic": "test1"})
        run_store.create_run("run-2", "task-2", {"topic": "test2"})

        runs = run_store.list_runs()
        assert len(runs) == 2

    def test_delete_run(self):
        """Test deleting a run."""
        run_store.create_run("test-run-1", "task-123", {"topic": "test"})

        success = run_store.delete_run("test-run-1")
        assert success is True

        run = run_store.get_run("test-run-1")
        assert run is None

    def test_get_stats(self):
        """Test getting run statistics."""
        run_store.create_run("run-1", "task-1", {"topic": "test1"})
        run_store.create_run("run-2", "task-2", {"topic": "test2"})
        run_store.update_run_status("run-1", RunStatus.SUCCESS)

        stats = run_store.get_stats()
        assert stats["total_runs"] == 2
        assert stats["by_status"][RunStatus.SUCCESS] == 1
        assert stats["by_status"][RunStatus.PENDING] == 1


class TestListRunsEndpoint:
    """Test the GET /api/v1/runs endpoint."""

    def test_list_runs_empty(self):
        """Test listing runs when none exist."""
        response = client.get("/api/v1/runs")
        assert response.status_code == 200
        data = response.json()
        assert data["runs"] == []
        assert data["count"] == 0

    def test_list_runs_with_data(self):
        """Test listing runs with data."""
        # Create some runs directly in the store
        run_store.create_run("run-1", "task-1", {"topic": "test1"})
        run_store.create_run("run-2", "task-2", {"topic": "test2"})

        response = client.get("/api/v1/runs")
        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 2
        assert len(data["runs"]) == 2

    def test_list_runs_with_pagination(self):
        """Test listing runs with pagination."""
        for i in range(5):
            run_store.create_run(f"run-{i}", f"task-{i}", {"topic": f"test{i}"})

        response = client.get("/api/v1/runs?limit=2&offset=1")
        assert response.status_code == 200
        data = response.json()
        assert data["limit"] == 2
        assert data["offset"] == 1
        assert len(data["runs"]) == 2


class TestCreateRunEndpoint:
    """Test the POST /api/v1/runs endpoint."""

    @patch('backend.app.main.CELERY_AVAILABLE', False)
    def test_create_run_celery_unavailable(self):
        """Test creating a run when Celery is unavailable."""
        response = client.post(
            "/api/v1/runs",
            json={"topic": "test"}
        )
        assert response.status_code == 503
        assert "Celery is not available" in response.json()["detail"]

    @patch('backend.app.main.CELERY_AVAILABLE', True)
    @patch('backend.app.main.run_writer_team_task')
    def test_create_run_success(self, mock_task):
        """Test successfully creating a run."""
        # Mock the Celery task
        mock_result = MagicMock()
        mock_result.id = "task-abc123"
        mock_task.delay.return_value = mock_result

        response = client.post(
            "/api/v1/runs",
            json={"topic": "space exploration", "num_facts": 5, "style": "sci-fi"}
        )

        assert response.status_code == 200
        data = response.json()

        assert "run_id" in data
        assert data["run_id"].startswith("run-")
        assert data["status"] == "pending"
        assert "task-abc123" in data["message"]

        # Verify task was called
        mock_task.delay.assert_called_once()
        call_args = mock_task.delay.call_args[0][0]
        assert call_args["topic"] == "space exploration"
        assert call_args["num_facts"] == 5
        assert call_args["style"] == "sci-fi"

    @patch('backend.app.main.CELERY_AVAILABLE', True)
    @patch('backend.app.main.run_writer_team_task')
    def test_create_run_with_defaults(self, mock_task):
        """Test creating a run with default parameters."""
        mock_result = MagicMock()
        mock_result.id = "task-def456"
        mock_task.delay.return_value = mock_result

        response = client.post(
            "/api/v1/runs",
            json={"topic": "AI"}
        )

        assert response.status_code == 200
        call_args = mock_task.delay.call_args[0][0]
        assert call_args["num_facts"] == 3  # default
        assert call_args["style"] == "creative"  # default

    @patch('backend.app.main.CELERY_AVAILABLE', True)
    @patch('backend.app.main.run_writer_team_task')
    def test_create_run_stores_metadata(self, mock_task):
        """Test that run metadata is stored."""
        mock_result = MagicMock()
        mock_result.id = "task-store123"
        mock_task.delay.return_value = mock_result

        response = client.post(
            "/api/v1/runs",
            json={"topic": "test"}
        )

        data = response.json()
        run_id = data["run_id"]

        # Verify run is in store
        run = run_store.get_run(run_id)
        assert run is not None
        assert run["task_id"] == "task-store123"
        assert run["input"]["topic"] == "test"


class TestGetRunStatusEndpoint:
    """Test the GET /api/v1/runs/{run_id} endpoint."""

    def test_get_run_status_not_found(self):
        """Test getting status of non-existent run."""
        response = client.get("/api/v1/runs/nonexistent")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"]

    def test_get_run_status_pending(self):
        """Test getting status of a pending run."""
        run_store.create_run("run-pending", "task-123", {"topic": "test"})

        response = client.get("/api/v1/runs/run-pending")
        assert response.status_code == 200
        data = response.json()

        assert data["run_id"] == "run-pending"
        assert data["task_id"] == "task-123"
        assert data["status"] == "pending"
        assert data["result"] is None

    def test_get_run_status_success(self):
        """Test getting status of a successful run."""
        run_store.create_run("run-success", "task-456", {"topic": "test"})
        run_store.update_run_status(
            "run-success",
            RunStatus.SUCCESS,
            result={"draft": "test story", "facts": ["fact1", "fact2"]}
        )

        response = client.get("/api/v1/runs/run-success")
        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "success"
        assert data["result"]["draft"] == "test story"
        assert len(data["result"]["facts"]) == 2

    def test_get_run_status_failure(self):
        """Test getting status of a failed run."""
        run_store.create_run("run-fail", "task-789", {"topic": "test"})
        run_store.update_run_status(
            "run-fail",
            RunStatus.FAILURE,
            error="Task failed due to error"
        )

        response = client.get("/api/v1/runs/run-fail")
        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "failure"
        assert data["error"] == "Task failed due to error"


class TestGetRunResultEndpoint:
    """Test the GET /api/v1/runs/{run_id}/result endpoint."""

    def test_get_result_not_found(self):
        """Test getting result of non-existent run."""
        response = client.get("/api/v1/runs/nonexistent/result")
        assert response.status_code == 404

    def test_get_result_not_completed(self):
        """Test getting result of incomplete run."""
        run_store.create_run("run-pending", "task-123", {"topic": "test"})

        response = client.get("/api/v1/runs/run-pending/result")
        assert response.status_code == 400
        assert "not completed successfully" in response.json()["detail"]

    def test_get_result_success(self):
        """Test getting result of successful run."""
        run_store.create_run("run-complete", "task-complete", {"topic": "test"})
        result = {
            "draft": "A great story",
            "facts": ["fact1", "fact2"],
            "logs": ["log1", "log2"],
            "metadata": {"status": "success"}
        }
        run_store.update_run_status("run-complete", RunStatus.SUCCESS, result=result)

        response = client.get("/api/v1/runs/run-complete/result")
        assert response.status_code == 200
        data = response.json()

        assert data["draft"] == "A great story"
        assert len(data["facts"]) == 2
        assert len(data["logs"]) == 2


class TestDeleteRunEndpoint:
    """Test the DELETE /api/v1/runs/{run_id} endpoint."""

    def test_delete_run_not_found(self):
        """Test deleting non-existent run."""
        response = client.delete("/api/v1/runs/nonexistent")
        assert response.status_code == 404

    def test_delete_run_success(self):
        """Test successfully deleting a run."""
        run_store.create_run("run-delete", "task-del", {"topic": "test"})

        response = client.delete("/api/v1/runs/run-delete")
        assert response.status_code == 200
        assert "deleted successfully" in response.json()["message"]

        # Verify run is deleted
        run = run_store.get_run("run-delete")
        assert run is None


class TestStatsEndpoint:
    """Test the GET /api/v1/stats endpoint."""

    def test_get_stats_empty(self):
        """Test getting stats with no runs."""
        response = client.get("/api/v1/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["total_runs"] == 0

    def test_get_stats_with_runs(self):
        """Test getting stats with various runs."""
        run_store.create_run("run-1", "task-1", {"topic": "test1"})
        run_store.create_run("run-2", "task-2", {"topic": "test2"})
        run_store.create_run("run-3", "task-3", {"topic": "test3"})

        run_store.update_run_status("run-1", RunStatus.SUCCESS)
        run_store.update_run_status("run-2", RunStatus.FAILURE)

        response = client.get("/api/v1/stats")
        assert response.status_code == 200
        data = response.json()

        assert data["total_runs"] == 3
        assert data["by_status"]["success"] == 1
        assert data["by_status"]["failure"] == 1
        assert data["by_status"]["pending"] == 1


class TestIntegrationFlow:
    """Integration tests for the complete enqueue → status flow."""

    @patch('backend.app.main.CELERY_AVAILABLE', True)
    @patch('backend.app.main.run_writer_team_task')
    def test_complete_flow_create_and_check(self, mock_task):
        """Test complete flow: create run → check status → get result."""
        # Step 1: Create run
        mock_result = MagicMock()
        mock_result.id = "task-integration"
        mock_task.delay.return_value = mock_result

        create_response = client.post(
            "/api/v1/runs",
            json={"topic": "integration test", "num_facts": 3}
        )
        assert create_response.status_code == 200
        run_id = create_response.json()["run_id"]

        # Step 2: Check status (pending)
        status_response = client.get(f"/api/v1/runs/{run_id}")
        assert status_response.status_code == 200
        assert status_response.json()["status"] == "pending"

        # Step 3: Simulate task completion
        result = {
            "draft": "Integration test story",
            "facts": ["fact1", "fact2", "fact3"],
            "logs": ["log1"],
            "metadata": {"status": "success"}
        }
        run_store.update_run_status(run_id, RunStatus.SUCCESS, result=result)

        # Step 4: Check status (success)
        status_response = client.get(f"/api/v1/runs/{run_id}")
        assert status_response.status_code == 200
        assert status_response.json()["status"] == "success"

        # Step 5: Get result
        result_response = client.get(f"/api/v1/runs/{run_id}/result")
        assert result_response.status_code == 200
        result_data = result_response.json()
        assert result_data["draft"] == "Integration test story"
        assert len(result_data["facts"]) == 3

    @patch('backend.app.main.CELERY_AVAILABLE', True)
    @patch('backend.app.main.run_writer_team_task')
    def test_multiple_runs(self, mock_task):
        """Test creating and tracking multiple runs."""
        mock_result = MagicMock()
        mock_result.id = "task-multi"
        mock_task.delay.return_value = mock_result

        run_ids = []
        for i in range(3):
            response = client.post(
                "/api/v1/runs",
                json={"topic": f"test{i}"}
            )
            run_ids.append(response.json()["run_id"])

        # List all runs
        list_response = client.get("/api/v1/runs")
        assert list_response.status_code == 200
        assert list_response.json()["count"] == 3

        # Check each run exists
        for run_id in run_ids:
            response = client.get(f"/api/v1/runs/{run_id}")
            assert response.status_code == 200


class TestStreamEndpoint:
    """Test the GET /api/v1/runs/{run_id}/stream SSE endpoint."""

    def test_stream_run_not_found(self):
        """Test streaming for non-existent run."""
        import json
        response = client.get("/api/v1/runs/nonexistent/stream")

        assert response.status_code == 200
        assert response.headers["content-type"] == "text/event-stream; charset=utf-8"

        # Parse SSE events from response text
        events = []
        for line in response.text.strip().split("\n"):
            if line.startswith("data: "):
                data = json.loads(line[6:])  # Skip "data: " prefix
                events.append(data)

        assert len(events) > 0
        assert events[0]["error"] == "Run not found"

    def test_stream_run_success(self):
        """Test streaming for a successful run."""
        import json

        # Create a run
        run_store.create_run("stream-run-1", "task-stream", {"topic": "test"})

        # Update it to success with result
        result = {
            "draft": "Test story",
            "facts": ["fact1", "fact2"],
            "logs": ["log1", "log2"],
            "metadata": {"status": "success"}
        }
        run_store.update_run_status("stream-run-1", RunStatus.SUCCESS, result=result)

        # Connect to stream
        response = client.get("/api/v1/runs/stream-run-1/stream")

        assert response.status_code == 200

        # Parse SSE events
        events = []
        for line in response.text.strip().split("\n"):
            if line.startswith("data: "):
                data = json.loads(line[6:])
                events.append(data)

        # Verify we got the expected events
        event_types = [e.get("type") for e in events]
        assert "status" in event_types
        assert "result" in event_types
        assert "complete" in event_types

        # Find result event and verify data
        result_events = [e for e in events if e.get("type") == "result"]
        assert len(result_events) > 0
        assert result_events[0]["data"]["draft"] == "Test story"

    @patch('backend.app.main.asyncio.sleep')
    def test_stream_run_pending(self, mock_sleep):
        """Test streaming returns events for pending run that completes."""
        import json

        # Mock asyncio.sleep to return immediately
        async def instant_sleep(seconds):
            # Update run to success after first poll
            run_store.update_run_status("stream-run-2", RunStatus.SUCCESS, result={
                "draft": "Quick story",
                "facts": ["fact"],
                "logs": ["log"],
                "metadata": {}
            })

        mock_sleep.side_effect = instant_sleep

        # Create a pending run
        run_store.create_run("stream-run-2", "task-stream-2", {"topic": "test"})

        # Start streaming
        response = client.get("/api/v1/runs/stream-run-2/stream")

        assert response.status_code == 200

        # Parse SSE events
        events = []
        for line in response.text.strip().split("\n"):
            if line.startswith("data: "):
                data = json.loads(line[6:])
                events.append(data)

        # Verify we got status transitions
        event_types = [e.get("type") for e in events]
        assert "status" in event_types
        assert "complete" in event_types
