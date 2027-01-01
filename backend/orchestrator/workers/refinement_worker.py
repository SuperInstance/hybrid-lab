#!/usr/bin/env python3
"""
Refinement Worker - Milestone 4

Analyzes test failures from executor output and generates improved patches
through iterative refinement.

Usage:
    python -m workers.refinement_worker --once
    python -m workers.refinement_worker --continuous --poll-interval 10
"""

import argparse
import os
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Dict, List, Optional

from app.adapters.model_adapter import ModelAdapter
from app.db import SessionLocal
from app.crud import get_session, update_session_status
from app.models import SessionStatus
from prompts.executor_prompt import render_patch_refinement_prompt


class RefinementWorker:
    """
    Refinement worker that improves failed executor results.

    Workflow:
    1. Find sessions with executor failures (test_result.status == "failed")
    2. Extract test failure messages
    3. Generate refined patches using LLM with failure context
    4. Apply refined patches to new git sandbox
    5. Run tests again
    6. Repeat up to max_iterations (default: 3)
    7. Update session with refinement results
    """

    def __init__(
        self,
        provider: str = "local",
        dry_run: bool = False,
        max_iterations: int = 3,
        workspace_dir: Optional[str] = None,
    ):
        """
        Initialize refinement worker.

        Args:
            provider: Model provider (local, openai, anthropic)
            dry_run: If true, don't update database
            max_iterations: Maximum refinement attempts per session
            workspace_dir: Directory for git sandbox
        """
        self.adapter = ModelAdapter(provider=provider)
        self.provider = provider
        self.dry_run = dry_run
        self.max_iterations = max_iterations
        self.workspace_dir = workspace_dir or tempfile.mkdtemp(prefix="refine_ws_")
        self.processed_count = 0

        print("Refinement Worker initialized:")
        print(f"  Provider: {self.provider}")
        print(f"  Max iterations: {self.max_iterations}")
        print(f"  Workspace: {self.workspace_dir}")
        print(f"  Dry run: {self.dry_run}")

    def _refinement_blocked_reason(self, session) -> Optional[str]:
        """Return why this session cannot be refined, or None if it can.

        Split out of process_session so that method stays under the
        project's max-complexity limit.  The messages are unchanged; the
        caller prints them with the same "  x " prefix as before.
        """
        if not session:
            return "Session not found"

        output_json = session.output_json or {}
        if "executor_result" not in output_json:
            return "No executor_result found"

        test_result = output_json["executor_result"].get("test_result", {})
        if test_result.get("status") != "failed":
            return f"Test status is {test_result.get('status')}, expected 'failed'"

        current_iteration = len(output_json.get("refinement_iterations", []))
        if current_iteration >= self.max_iterations:
            return f"Already refined {current_iteration} times (max: {self.max_iterations})"

        return None

    def process_session(self, session_id: str) -> bool:
        """
        Process a single session with test failures.

        Args:
            session_id: Session UUID

        Returns:
            True if processed successfully, False otherwise
        """
        print(f"\n[Refinement] Processing session {session_id}...")

        with self._get_db_context() as db:
            session = get_session(db, session_id)

            blocked_reason = self._refinement_blocked_reason(session)
            if blocked_reason is not None:
                print(f"  ✗ {blocked_reason}")
                return False

            executor_result = session.output_json["executor_result"]
            test_result = executor_result.get("test_result", {})

            # Check if already refined too many times
            refinement_iterations = session.output_json.get("refinement_iterations", [])
            current_iteration = len(refinement_iterations)

            print(f"  Title: {session.title}")
            print(f"  Current iteration: {current_iteration}")
            print(f"  Test failures: {test_result.get('failed', 0)}")

            # Update to processing
            if not self.dry_run:
                update_session_status(db, session_id, SessionStatus.PROCESSING)

            try:
                # Extract failure messages
                print("  [1/4] Analyzing test failures...")
                failures = self._extract_test_failures(test_result)
                print(f"  ✓ Extracted {len(failures)} failure message(s)")

                # Generate refined patches
                print("  [2/4] Generating refined patches...")
                refined_patches = self._generate_refined_patches(session, executor_result, failures)

                if "error" in refined_patches:
                    print(f"  ✗ Refinement failed: {refined_patches['error']}")
                    if not self.dry_run:
                        self._record_failed_refinement(db, session, current_iteration + 1, refined_patches["error"])
                    return False

                print(f"  ✓ Generated {len(refined_patches.get('patches', []))} refined patch(es)")

                # Create git sandbox
                print("  [3/4] Creating git sandbox...")
                sandbox_path = self._create_git_sandbox(session_id, current_iteration + 1)
                print(f"  ✓ Sandbox: {sandbox_path}")

                # Apply refined patches
                applied_count = 0
                for patch in refined_patches.get("patches", []):
                    file_path = patch["file_path"]
                    content = patch["content"]

                    # Create parent dirs
                    full_path = os.path.join(sandbox_path, file_path)
                    os.makedirs(os.path.dirname(full_path), exist_ok=True)

                    # Write file
                    with open(full_path, "w") as f:
                        f.write(content)

                    # Git add
                    subprocess.run(["git", "add", file_path], cwd=sandbox_path, check=True, capture_output=True)
                    applied_count += 1

                if applied_count > 0:
                    subprocess.run(
                        [
                            "git",
                            "commit",
                            "-m",
                            f"Refinement iteration {current_iteration + 1}: Apply {applied_count} patch(es)",
                        ],
                        cwd=sandbox_path,
                        check=True,
                        capture_output=True,
                    )

                print(f"  ✓ Applied {applied_count} patch(es)")

                # Run tests
                print("  [4/4] Running tests...")
                test_result = self._run_tests(sandbox_path)

                print(f"  ✓ Tests: {test_result['status']}")
                print(f"    Passed: {test_result.get('passed', 0)}")
                print(f"    Failed: {test_result.get('failed', 0)}")

                # Store refinement iteration
                if not self.dry_run:
                    self._record_refinement_iteration(
                        db,
                        session,
                        current_iteration + 1,
                        refined_patches.get("patches", []),
                        test_result,
                        sandbox_path,
                        failures,
                    )

                # Update final status
                if test_result["status"] in ["passed", "skipped"]:
                    print(f"  ✓ Session {session_id} refinement successful!")
                    if not self.dry_run:
                        update_session_status(db, session_id, SessionStatus.COMPLETED)
                else:
                    print(f"  ⚠ Session {session_id} still has failures, may need more iterations")
                    if not self.dry_run:
                        update_session_status(db, session_id, SessionStatus.FAILED)

                self.processed_count += 1
                return True

            except Exception as e:
                print(f"  ✗ Exception: {str(e)}")
                if not self.dry_run:
                    self._record_failed_refinement(db, session, current_iteration + 1, str(e))
                return False

    def _extract_test_failures(self, test_result: Dict) -> List[str]:
        """
        Extract failure messages from test result.

        Args:
            test_result: Test result dict from executor

        Returns:
            List of failure message strings
        """
        failures = []
        output = test_result.get("output", "")

        # Parse pytest output for failures
        lines = output.split("\n")
        collecting_failure = False
        current_failure = []

        for line in lines:
            # Detect FAILED line
            if " FAILED " in line:
                if current_failure:
                    failures.append("\n".join(current_failure))
                current_failure = [line]
                collecting_failure = True

            # Collect failure details
            elif collecting_failure:
                if line.strip().startswith("___") or line.strip().startswith("==="):
                    # End of failure block
                    if current_failure:
                        failures.append("\n".join(current_failure))
                    current_failure = []
                    collecting_failure = False
                else:
                    current_failure.append(line)

        # Add last failure
        if current_failure:
            failures.append("\n".join(current_failure))

        # If no structured failures found, return generic message
        if not failures:
            failures = [f"Tests failed with {test_result.get('failed', 0)} failure(s). See test output for details."]

        return failures

    def _generate_refined_patches(self, session, executor_result: Dict, failures: List[str]) -> Dict:
        """
        Generate refined patches using LLM with failure context.

        Args:
            session: Session object
            executor_result: Previous executor result with patches
            failures: List of test failure messages

        Returns:
            Dict with refined patches or error
        """
        # Build refinement prompt
        prompt = render_patch_refinement_prompt(
            session, previous_patches=executor_result.get("patches", []), test_failures=failures
        )

        # Call model adapter
        response = self.adapter.send(
            prompt=prompt,
            context={
                "session_id": str(session.id),
                "task_type": "refinement",
                "title": session.title,
                "iteration": len(session.output_json.get("refinement_iterations", [])) + 1,
            },
            model_hint=session.model_hint,
        )

        if "error" in response:
            return {"error": response["error"]}

        # Parse patches from response (same format as executor)
        patches = self._parse_patches_from_response(response.get("text", ""))

        return {
            "patches": patches,
            "model": response.get("model"),
            "provider": response.get("provider"),
            "text": response.get("text", ""),
        }

    def _parse_patches_from_response(self, text: str) -> List[Dict]:
        """Extract patches from LLM response (same as executor)."""
        patches = []
        lines = text.split("\n")
        current_file = None
        current_content = []
        in_code_block = False

        for line in lines:
            # Detect file marker
            if line.strip().startswith("# File:") or line.strip().startswith("## File:"):
                # Save previous patch
                if current_file and current_content:
                    patches.append(
                        {"file_path": current_file, "content": "\n".join(current_content), "action": "create"}
                    )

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
            patches.append({"file_path": current_file, "content": "\n".join(current_content), "action": "create"})

        return patches

    def _create_git_sandbox(self, session_id: str, iteration: int) -> str:
        """Create git sandbox for refinement iteration."""
        sandbox_path = os.path.join(self.workspace_dir, f"session_{session_id}_iter{iteration}")
        os.makedirs(sandbox_path, exist_ok=True)

        # Initialize git repo
        subprocess.run(["git", "init"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "refinement@hybrid-lab.local"],
            cwd=sandbox_path,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Refinement Worker"], cwd=sandbox_path, check=True, capture_output=True
        )

        # Create initial commit
        subprocess.run(
            ["git", "commit", "--allow-empty", "-m", "Initial commit"],
            cwd=sandbox_path,
            check=True,
            capture_output=True,
        )

        # Create refinement branch
        subprocess.run(
            ["git", "checkout", "-b", f"refinement-{session_id[:8]}-iter{iteration}"],
            cwd=sandbox_path,
            check=True,
            capture_output=True,
        )

        return sandbox_path

    def _run_tests(self, sandbox_path: str) -> Dict:
        """Run tests in sandbox directory (same as executor)."""
        pytest_path = os.path.join(sandbox_path, "tests")

        if not os.path.exists(pytest_path):
            return {"status": "skipped", "message": "No tests directory found", "passed": 0, "failed": 0}

        try:
            result = subprocess.run(
                ["pytest", "tests", "-v", "--tb=short"], cwd=sandbox_path, capture_output=True, text=True, timeout=60
            )

            passed = result.stdout.count(" PASSED")
            failed = result.stdout.count(" FAILED")

            return {
                "status": "passed" if result.returncode == 0 else "failed",
                "passed": passed,
                "failed": failed,
                "output": result.stdout[-1000:],
                "returncode": result.returncode,
            }

        except subprocess.TimeoutExpired:
            return {"status": "timeout", "message": "Tests timed out after 60s", "passed": 0, "failed": 0}
        except Exception as e:
            return {"status": "error", "message": str(e), "passed": 0, "failed": 0}

    def _record_refinement_iteration(
        self,
        db,
        session,
        iteration: int,
        patches: List[Dict],
        test_result: Dict,
        sandbox_path: str,
        failures: List[str],
    ):
        """Record refinement iteration in session.output_json."""
        output = session.output_json or {}

        if "refinement_iterations" not in output:
            output["refinement_iterations"] = []

        output["refinement_iterations"].append(
            {
                "iteration": iteration,
                "patches": patches,
                "test_result": test_result,
                "sandbox_path": sandbox_path,
                "previous_failures": failures,
                "timestamp": datetime.now().isoformat(),
            }
        )

        session.output_json = output
        db.commit()

    def _record_failed_refinement(self, db, session, iteration: int, error: str):
        """Record failed refinement attempt."""
        output = session.output_json or {}

        if "refinement_iterations" not in output:
            output["refinement_iterations"] = []

        output["refinement_iterations"].append(
            {"iteration": iteration, "error": error, "timestamp": datetime.now().isoformat()}
        )

        session.output_json = output
        update_session_status(db, str(session.id), SessionStatus.FAILED, output_json=output)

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
        Process all failed executor sessions once.

        Returns:
            Number of sessions processed
        """
        print("\n[Refinement Worker] Running in single-shot mode")

        with self._get_db_context() as db:
            # Find failed executor sessions
            from sqlalchemy import and_
            from app.models import Session

            failed_sessions = (
                db.query(Session)
                .filter(and_(Session.status == SessionStatus.FAILED, Session.output_json.isnot(None)))
                .all()
            )

            # Filter to only those with executor failures
            pending_refinement = []
            for s in failed_sessions:
                if (
                    s.output_json
                    and "executor_result" in s.output_json
                    and s.output_json["executor_result"].get("test_result", {}).get("status") == "failed"
                ):

                    # Check iteration limit
                    iterations = len(s.output_json.get("refinement_iterations", []))
                    if iterations < self.max_iterations:
                        pending_refinement.append(s)

            print(f"Found {len(pending_refinement)} session(s) needing refinement")

            if not pending_refinement:
                print("No sessions to process")
                return 0

            for session in pending_refinement:
                self.process_session(str(session.id))

        print(f"\nProcessed {self.processed_count} session(s)")
        return self.processed_count

    def run_continuous(self, poll_interval: int = 5):
        """
        Run continuously, polling for failed sessions.

        Args:
            poll_interval: Seconds between polls
        """
        print(f"\n[Refinement Worker] Running in continuous mode (poll every {poll_interval}s)")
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
    parser = argparse.ArgumentParser(description="Refinement Worker - Improve failed executor results")

    parser.add_argument("--once", action="store_true", help="Process sessions once and exit")

    parser.add_argument("--continuous", action="store_true", help="Run continuously (polling mode)")

    parser.add_argument("--poll-interval", type=int, default=5, help="Polling interval in seconds (default: 5)")

    parser.add_argument(
        "--provider", choices=["local", "openai", "anthropic"], default="local", help="Model provider (default: local)"
    )

    parser.add_argument(
        "--max-iterations", type=int, default=3, help="Maximum refinement iterations per session (default: 3)"
    )

    parser.add_argument("--dry-run", action="store_true", help="Don't update database, just simulate")

    parser.add_argument("--workspace", type=str, help="Workspace directory for git sandboxes")

    args = parser.parse_args()

    # Validate mode
    if not args.once and not args.continuous:
        parser.error("Must specify --once or --continuous")

    # Create worker
    worker = RefinementWorker(
        provider=args.provider, dry_run=args.dry_run, max_iterations=args.max_iterations, workspace_dir=args.workspace
    )

    # Run
    if args.once:
        worker.run_once()
    else:
        worker.run_continuous(poll_interval=args.poll_interval)


if __name__ == "__main__":
    main()
