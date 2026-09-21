"""
In-memory run store for tracking run status and results.

This is a simple in-memory implementation suitable for development and testing.
For production, replace with a persistent store (Redis, PostgreSQL, etc.).
"""

import time
from typing import Dict, Optional, Any
from datetime import datetime
from enum import Enum


class RunStatus(str, Enum):
    """Run status enumeration."""
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILURE = "failure"


class RunStore:
    """
    In-memory store for tracking runs.

    Thread-safe singleton implementation for storing run metadata,
    status, and results.

    Note: Data is lost on server restart. For production, use
    a persistent store like Redis or PostgreSQL.
    """

    _instance = None
    _runs: Dict[str, Dict[str, Any]] = {}

    def __new__(cls):
        """Singleton pattern to ensure one instance."""
        if cls._instance is None:
            cls._instance = super(RunStore, cls).__new__(cls)
            cls._runs = {}
        return cls._instance

    def create_run(
        self,
        run_id: str,
        task_id: str,
        input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Create a new run entry.

        Args:
            run_id: Unique run identifier.
            task_id: Celery task ID.
            input_data: Input parameters for the run.

        Returns:
            Run metadata dictionary.
        """
        run_data = {
            "run_id": run_id,
            "task_id": task_id,
            "status": RunStatus.PENDING,
            "input": input_data,
            "result": None,
            "error": None,
            "feedback": [],  # List of feedback entries
            "revisions": [],  # List of revision run IDs
            "parent_run_id": None,  # ID of parent run (if this is a revision)
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "started_at": None,
            "completed_at": None,
        }

        self._runs[run_id] = run_data
        return run_data

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """
        Get run by ID.

        Args:
            run_id: Run identifier.

        Returns:
            Run data dictionary or None if not found.
        """
        return self._runs.get(run_id)

    def update_run_status(
        self,
        run_id: str,
        status: RunStatus,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None
    ) -> bool:
        """
        Update run status and results.

        Args:
            run_id: Run identifier.
            status: New status.
            result: Result data (for success status).
            error: Error message (for failure status).

        Returns:
            True if updated successfully, False if run not found.
        """
        run = self._runs.get(run_id)
        if not run:
            return False

        run["status"] = status
        run["updated_at"] = datetime.utcnow().isoformat()

        if status == RunStatus.PROCESSING and not run["started_at"]:
            run["started_at"] = datetime.utcnow().isoformat()

        if status in [RunStatus.SUCCESS, RunStatus.FAILURE]:
            run["completed_at"] = datetime.utcnow().isoformat()

        if result:
            run["result"] = result

        if error:
            run["error"] = error

        return True

    def list_runs(self, limit: int = 100, offset: int = 0) -> list:
        """
        List all runs.

        Args:
            limit: Maximum number of runs to return.
            offset: Number of runs to skip.

        Returns:
            List of run dictionaries.
        """
        runs = list(self._runs.values())
        # Sort by created_at descending (most recent first)
        runs.sort(key=lambda x: x["created_at"], reverse=True)
        return runs[offset:offset + limit]

    def delete_run(self, run_id: str) -> bool:
        """
        Delete a run.

        Args:
            run_id: Run identifier.

        Returns:
            True if deleted, False if not found.
        """
        if run_id in self._runs:
            del self._runs[run_id]
            return True
        return False

    def clear_all(self) -> int:
        """
        Clear all runs (useful for testing).

        Returns:
            Number of runs cleared.
        """
        count = len(self._runs)
        self._runs.clear()
        return count

    def add_feedback(
        self,
        run_id: str,
        feedback_data: Dict[str, Any]
    ) -> bool:
        """
        Add feedback to a run.

        Args:
            run_id: Run identifier.
            feedback_data: Feedback data with timestamp.

        Returns:
            True if added successfully, False if run not found.
        """
        run = self._runs.get(run_id)
        if not run:
            return False

        # Add timestamp if not present
        if "timestamp" not in feedback_data:
            feedback_data["timestamp"] = datetime.utcnow().isoformat()

        # Initialize feedback list if not present (for backward compatibility)
        if "feedback" not in run:
            run["feedback"] = []

        run["feedback"].append(feedback_data)
        run["updated_at"] = datetime.utcnow().isoformat()
        return True

    def add_revision(
        self,
        parent_run_id: str,
        revision_run_id: str
    ) -> bool:
        """
        Link a revision run to its parent run.

        Args:
            parent_run_id: ID of the original run.
            revision_run_id: ID of the revision run.

        Returns:
            True if linked successfully, False if parent not found.
        """
        parent_run = self._runs.get(parent_run_id)
        if not parent_run:
            return False

        # Initialize revisions list if not present (for backward compatibility)
        if "revisions" not in parent_run:
            parent_run["revisions"] = []

        parent_run["revisions"].append(revision_run_id)
        parent_run["updated_at"] = datetime.utcnow().isoformat()

        # Set parent_run_id on revision
        revision_run = self._runs.get(revision_run_id)
        if revision_run:
            revision_run["parent_run_id"] = parent_run_id

        return True

    def get_stats(self) -> Dict[str, Any]:
        """
        Get run statistics.

        Returns:
            Dictionary with run statistics.
        """
        total = len(self._runs)
        status_counts = {
            RunStatus.PENDING: 0,
            RunStatus.PROCESSING: 0,
            RunStatus.SUCCESS: 0,
            RunStatus.FAILURE: 0,
        }

        for run in self._runs.values():
            status = run["status"]
            if status in status_counts:
                status_counts[status] += 1

        return {
            "total_runs": total,
            "by_status": status_counts,
        }


# Global singleton instance
run_store = RunStore()
