#!/usr/bin/env python3
"""
Executor Worker - Milestone 3

Reads planner output, generates code patches, applies them in git sandbox,
runs tests, and reports results.

Usage:
    python -m workers.executor_worker --once
    python -m workers.executor_worker --continuous --poll-interval 10
"""

import argparse
import json
import os
import subprocess
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.adapters.model_adapter import ModelAdapter
from app.db import SessionLocal
from app.crud import get_session, update_session_status, list_sessions
from app.models import SessionStatus
from prompts.executor_prompt import render_executor_prompt


class ExecutorWorker:
    """
    Executor worker that processes completed planner sessions.

    Workflow:
    1. Find sessions with status=completed (planner finished)
    2. Read plan_steps from output_json
    3. Generate patches using LLM
    4. Create git sandbox branch
    5. Apply patches
    6. Run tests
    7. Update session status with results
    """

    def __init__(
        self,
        provider: str = "local",
        dry_run: bool = False,
        workspace_dir: Optional[str] = None
    ):
        """
        Initialize executor worker.

        Args:
            provider: Model provider (local, openai, anthropic)
            dry_run: If true, don't update database
            workspace_dir: Directory for git sandbox (default: temp dir)
        """
        self.adapter = ModelAdapter(provider=provider)
        self.provider = provider
        self.dry_run = dry_run
        self.workspace_dir = workspace_dir or tempfile.mkdtemp(prefix="executor_ws_")
        self.processed_count = 0

        print(f"Executor Worker initialized:")
        print(f"  Provider: {self.provider}")
        print(f"  Workspace: {self.workspace_dir}")
        print(f"  Dry run: {self.dry_run}")

    def process_session(self, session_id: str) -> bool:
        """
        Process a single session.

        Args:
            session_id: Session UUID

        Returns:
            True if processed successfully, False otherwise
        """
        print(f"\n[Executor] Processing session {session_id}...")

        with self._get_db_context() as db:
            session = get_session(db, session_id)

            if not session:
                print(f"  ✗ Session not found")
                return False

            # Check if planner completed
            if session.status != SessionStatus.COMPLETED:
                print(f"  ✗ Session status is {session.status.value}, expected 'completed'")
                return False

            if not session.output_json or "plan_steps" not in session.output_json:
                print(f"  ✗ No plan_steps found in output_json")
                return False

            print(f"  Title: {session.title}")
            print(f"  Plan steps: {len(session.output_json['plan_steps'])}")

            # Update to processing
            if not self.dry_run:
                update_session_status(db, session_id, SessionStatus.PROCESSING)

            try:
                # Generate patches
                print(f"  [1/4] Generating patches...")
                patches = self._generate_patches(session)

                if "error" in patches:
                    print(f"  ✗ Patch generation failed: {patches['error']}")
                    if not self.dry_run:
                        update_session_status(
                            db, session_id, SessionStatus.FAILED,
                            output_json={**session.output_json, "executor_error": patches["error"]}
                        )
                    return False

                print(f"  ✓ Generated {len(patches.get('patches', []))} patch(es)")

                # Create git sandbox
                print(f"  [2/4] Creating git sandbox...")
                sandbox_path = self._create_git_sandbox(session_id)
                print(f"  ✓ Sandbox: {sandbox_path}")

                # Apply patches
                print(f"  [3/4] Applying patches...")
                apply_result = self._apply_patches(sandbox_path, patches.get("patches", []))

                if not apply_result["success"]:
                    print(f"  ✗ Patch application failed: {apply_result['error']}")
                    if not self.dry_run:
                        update_session_status(
                            db, session_id, SessionStatus.FAILED,
                            output_json={**session.output_json, "executor_error": apply_result["error"]}
                        )
                    return False

                print(f"  ✓ Applied {apply_result['applied_count']} patch(es)")

                # Run tests
                print(f"  [4/4] Running tests...")
                test_result = self._run_tests(sandbox_path)

                print(f"  ✓ Tests: {test_result['status']}")
                print(f"    Passed: {test_result.get('passed', 0)}")
                print(f"    Failed: {test_result.get('failed', 0)}")

                # Store final result
                final_output = {
                    **session.output_json,
                    "executor_result": {
                        "patches": patches.get("patches", []),
                        "applied_count": apply_result["applied_count"],
                        "test_result": test_result,
                        "sandbox_path": sandbox_path,
                        "timestamp": datetime.now().isoformat()
                    }
                }

                final_status = SessionStatus.COMPLETED if test_result["status"] == "passed" else SessionStatus.FAILED

                if not self.dry_run:
                    update_session_status(db, session_id, final_status, output_json=final_output)

                print(f"  ✓ Session {session_id} completed with status: {final_status.value}")
                self.processed_count += 1
                return True

            except Exception as e:
                print(f"  ✗ Exception: {str(e)}")
                if not self.dry_run:
                    update_session_status(
                        db, session_id, SessionStatus.FAILED,
                        output_json={**session.output_json, "executor_error": str(e)}
                    )
                return False

    def _generate_patches(self, session) -> Dict:
        """
        Generate code patches using LLM.

        Args:
            session: Session object with plan_steps

        Returns:
            Dict with patches or error
        """
        # Build prompt from plan
        prompt = render_executor_prompt(session)

        # Call model adapter
        response = self.adapter.send(
            prompt=prompt,
            context={
                "session_id": str(session.id),
                "task_type": "code_generation",
                "title": session.title,
                "plan_steps": session.output_json.get("plan_steps", [])
            },
            model_hint=session.model_hint
        )

        if "error" in response:
            return {"error": response["error"]}

        # Parse patches from response
        patches = self._parse_patches_from_response(response.get("text", ""))

        return {
            "patches": patches,
            "model": response.get("model"),
            "provider": response.get("provider"),
            "text": response.get("text", "")
        }

    def _parse_patches_from_response(self, text: str) -> List[Dict]:
        """
        Extract patches from LLM response.

        Expected format:
        ```python
        # File: path/to/file.py
        [code content]
        ```

        Returns:
            List of {file_path, content, action} dicts
        """
        patches = []
        lines = text.split('\n')
        current_file = None
        current_content = []
        in_code_block = False

        for line in lines:
            # Detect file marker
            if line.strip().startswith("# File:") or line.strip().startswith("## File:"):
                # Save previous patch
                if current_file and current_content:
                    patches.append({
                        "file_path": current_file,
                        "content": '\n'.join(current_content),
                        "action": "create"  # or "modify"
                    })

                # Start new patch
                current_file = line.split(":", 1)[-1].strip()
                current_content = []
                in_code_block = False

            # Detect code block
            elif line.strip().startswith("```"):
                in_code_block = not in_code_block

            # Collect content
            elif in_code_block and current_file:
                current_content.append(line)

        # Save last patch
        if current_file and current_content:
            patches.append({
                "file_path": current_file,
                "content": '\n'.join(current_content),
                "action": "create"
            })

        return patches

    def _create_git_sandbox(self, session_id: str) -> str:
        """
        Create a git sandbox directory for isolated patch application.

        Args:
            session_id: Session UUID

        Returns:
            Path to sandbox directory
        """
        sandbox_path = os.path.join(self.workspace_dir, f"session_{session_id}")
        os.makedirs(sandbox_path, exist_ok=True)

        # Initialize git repo
        subprocess.run(["git", "init"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "executor@hybrid-lab.local"],
            cwd=sandbox_path, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "config", "user.name", "Executor Worker"],
            cwd=sandbox_path, check=True, capture_output=True
        )

        # Create initial commit
        subprocess.run(
            ["git", "commit", "--allow-empty", "-m", "Initial commit"],
            cwd=sandbox_path, check=True, capture_output=True
        )

        # Create executor branch
        subprocess.run(
            ["git", "checkout", "-b", f"executor-{session_id[:8]}"],
            cwd=sandbox_path, check=True, capture_output=True
        )

        return sandbox_path

    def _apply_patches(self, sandbox_path: str, patches: List[Dict]) -> Dict:
        """
        Apply patches to git sandbox.

        Args:
            sandbox_path: Path to sandbox directory
            patches: List of patch dicts

        Returns:
            Dict with success status and applied count
        """
        applied_count = 0

        for patch in patches:
            file_path = patch["file_path"]
            content = patch["content"]

            # Create parent directories
            full_path = os.path.join(sandbox_path, file_path)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)

            # Write file
            with open(full_path, 'w') as f:
                f.write(content)

            # Git add
            subprocess.run(["git", "add", file_path], cwd=sandbox_path, check=True, capture_output=True)

            applied_count += 1

        # Commit changes
        if applied_count > 0:
            subprocess.run(
                ["git", "commit", "-m", f"Apply {applied_count} patch(es)"],
                cwd=sandbox_path, check=True, capture_output=True
            )

        return {"success": True, "applied_count": applied_count}

    def _run_tests(self, sandbox_path: str) -> Dict:
        """
        Run tests in sandbox directory.

        Args:
            sandbox_path: Path to sandbox directory

        Returns:
            Dict with test results
        """
        # Check if pytest exists
        pytest_path = os.path.join(sandbox_path, "tests")

        if not os.path.exists(pytest_path):
            return {
                "status": "skipped",
                "message": "No tests directory found",
                "passed": 0,
                "failed": 0
            }

        # Run pytest
        try:
            result = subprocess.run(
                ["pytest", "tests", "-v", "--tb=short"],
                cwd=sandbox_path,
                capture_output=True,
                text=True,
                timeout=60
            )

            # Parse output
            passed = result.stdout.count(" PASSED")
            failed = result.stdout.count(" FAILED")

            return {
                "status": "passed" if result.returncode == 0 else "failed",
                "passed": passed,
                "failed": failed,
                "output": result.stdout[-1000:],  # Last 1000 chars
                "returncode": result.returncode
            }

        except subprocess.TimeoutExpired:
            return {
                "status": "timeout",
                "message": "Tests timed out after 60s",
                "passed": 0,
                "failed": 0
            }
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
                "passed": 0,
                "failed": 0
            }

    @contextmanager
    def _get_db_context(self):
        """Get database session context."""
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    def run_once(self) -> int:
        """
        Process all completed planner sessions once.

        Returns:
            Number of sessions processed
        """
        print(f"\n[Executor Worker] Running in single-shot mode")

        with self._get_db_context() as db:
            # Find completed sessions (planner finished)
            completed_sessions = list_sessions(db, status=SessionStatus.COMPLETED)

            # Filter to only those with plan_steps (not already executed)
            pending_execution = [
                s for s in completed_sessions
                if s.output_json and "plan_steps" in s.output_json
                and "executor_result" not in s.output_json
            ]

            print(f"Found {len(pending_execution)} session(s) ready for execution")

            if not pending_execution:
                print("No sessions to process")
                return 0

            for session in pending_execution:
                self.process_session(str(session.id))

        print(f"\nProcessed {self.processed_count} session(s)")
        return self.processed_count

    def run_continuous(self, poll_interval: int = 5):
        """
        Run continuously, polling for completed sessions.

        Args:
            poll_interval: Seconds between polls
        """
        print(f"\n[Executor Worker] Running in continuous mode (poll every {poll_interval}s)")
        print("Press Ctrl+C to stop")

        try:
            while True:
                timestamp = datetime.now().strftime("%H:%M:%S")
                print(f"\n[{timestamp}] Checking for sessions...")

                count = self.run_once()

                if count == 0:
                    print(f"[{timestamp}] No sessions to process")

                time.sleep(poll_interval)

        except KeyboardInterrupt:
            print("\n\nStopped by user")
            print(f"Total processed: {self.processed_count} session(s)")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Executor Worker - Process planner output and generate patches"
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="Process sessions once and exit"
    )

    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Run continuously (polling mode)"
    )

    parser.add_argument(
        "--poll-interval",
        type=int,
        default=5,
        help="Polling interval in seconds (default: 5)"
    )

    parser.add_argument(
        "--provider",
        choices=["local", "openai", "anthropic"],
        default="local",
        help="Model provider (default: local)"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Don't update database, just simulate"
    )

    parser.add_argument(
        "--workspace",
        type=str,
        help="Workspace directory for git sandboxes"
    )

    args = parser.parse_args()

    # Validate mode
    if not args.once and not args.continuous:
        parser.error("Must specify --once or --continuous")

    # Create worker
    worker = ExecutorWorker(
        provider=args.provider,
        dry_run=args.dry_run,
        workspace_dir=args.workspace
    )

    # Run
    if args.once:
        worker.run_once()
    else:
        worker.run_continuous(poll_interval=args.poll_interval)


if __name__ == "__main__":
    main()
