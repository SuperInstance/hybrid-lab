"""
Unit tests for the FastAPI backend.
"""

import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def test_health_endpoint():
    """Test the health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True


def test_root_endpoint():
    """Test the root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data


def test_list_runs():
    """Test listing runs."""
    response = client.get("/api/v1/runs")
    assert response.status_code == 200
    data = response.json()
    assert "runs" in data
    assert isinstance(data["runs"], list)


@patch('backend.app.main.CELERY_AVAILABLE', False)
def test_create_run():
    """Test creating a new run endpoint (Celery unavailable)."""
    response = client.post("/api/v1/runs", json={"topic": "test"})
    # Should return 503 when Celery is unavailable
    assert response.status_code == 503
    assert "Celery is not available" in response.json()["detail"]
