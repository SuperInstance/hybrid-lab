"""
Planner worker that processes approved sessions.

This worker:
1. Polls for approved sessions
2. Generates planning prompts from session data
3. Sends prompts to ModelAdapter
4. Validates and stores planner output
5. Updates session status and broadcasts events

Run with:
    python -m workers.planner_worker --once       # Process once and exit
    python -m workers.planner_worker --continuous # Run continuously
"""

import sys
import time
import argparse
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db import get_db_context
from app.crud import list_sessions, update_session_status
from app.models import SessionStatus
from app.adapters.model_adapter import ModelAdapter
from prompts.planner_prompt import render_planner_prompt


class PlannerWorker:
    """Worker that processes sessions and generates plans."""

    def __init__(self, provider: str = "local", dry_run: bool = False):
        """
        Initialize planner worker.

        Args:
            provider: Model provider to use (local, openai, anthropic)
            dry_run: If True, don't actually update database
        """
        self.adapter = ModelAdapter(provider=provider)
        self.dry_run = dry_run
        self.processed_count = 0

    def process_session(self, session_id: str) -> bool:
        """
        Process a single session.

        Args:
            session_id: Session UUID to process

        Returns:
            True if processed successfully, False otherwise
        """
        with get_db_context() as db:
            from app.crud import get_session

            session = get_session(db, session_id)

            if not session:
                print(f"Session {session_id} not found")
                return False

            if session.status != SessionStatus.APPROVED:
                print(f"Session {session_id} not approved (status: {session.status})")
                return False

            print(f"\n[Planner] Processing session {session_id}")
            print(f"  Title: {session.title}")
            print(f"  Model: {session.model_hint}")

            # Update status to processing
            if not self.dry_run:
                update_session_status(db, session_id, SessionStatus.PROCESSING)

            # Generate prompt
            prompt = render_planner_prompt(session)
            print(f"  Prompt length: {len(prompt)} chars")

            # Call model adapter
            try:
                response = self.adapter.send(
                    prompt=prompt,
                    context={
                        "session_id": session_id,
                        "task_type": "planning",
                        "title": session.title,
                        "description": session.description
                    },
                    model_hint=session.model_hint
                )

                if "error" in response:
                    print(f"  Error from adapter: {response['error']}")

                    if not self.dry_run:
                        update_session_status(
                            db,
                            session_id,
                            SessionStatus.FAILED,
                            output_json={"error": response["error"]}
                        )

                    return False

                # Parse and validate response
                output = self._parse_planner_output(response)

                print(f"  Model: {response.get('model', 'unknown')}")
                print(f"  Cost: ${response.get('cost', 0.0):.4f}")

                # Store result
                if not self.dry_run:
                    update_session_status(
                        db,
                        session_id,
                        SessionStatus.COMPLETED,
                        output_json=output,
                        actual_cost=response.get("cost", 0.0)
                    )

                print(f"  ✓ Session {session_id} completed")
                self.processed_count += 1

                return True

            except Exception as e:
                print(f"  Error processing session: {e}")

                if not self.dry_run:
                    update_session_status(
                        db,
                        session_id,
                        SessionStatus.FAILED,
                        output_json={"error": str(e)}
                    )

                return False

    def _parse_planner_output(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse and validate planner output.

        Args:
            response: Response from ModelAdapter

        Returns:
            Structured planner output
        """
        text = response.get("text", "")

        # For now, just structure the response
        # TODO: Parse JSON if model returns structured output
        output = {
            "plan_text": text,
            "model": response.get("model"),
            "provider": response.get("provider"),
            "usage": response.get("usage", {}),
            "timestamp": response.get("timestamp", datetime.now().isoformat()),
            "plan_steps": self._extract_steps(text),
            "suggested_patches": [],  # TODO: Extract from response
            "confidence": 0.8,  # TODO: Parse from response
            "rationale": text[:500]  # First 500 chars as rationale
        }

        return output

    def _extract_steps(self, text: str) -> list[str]:
        """
        Extract numbered steps from plan text.

        Args:
            text: Plan text

        Returns:
            List of step descriptions
        """
        steps = []
        lines = text.split('\n')

        for line in lines:
            line = line.strip()
            # Look for numbered steps: "1.", "1)", "Step 1:", etc.
            if any(line.startswith(f"{i}.") or line.startswith(f"{i})") for i in range(1, 20)):
                # Remove number prefix
                step = line.split('.', 1)[-1].split(')', 1)[-1].strip()
                if step:
                    steps.append(step)

        return steps if steps else ["Plan generated (see plan_text for details)"]

    def run_once(self) -> int:
        """
        Process approved sessions once and exit.

        Returns:
            Number of sessions processed
        """
        print("\n[Planner Worker] Running in single-shot mode")

        with get_db_context() as db:
            # Get approved sessions
            approved_sessions = list_sessions(
                db,
                limit=10,
                status=SessionStatus.APPROVED
            )

            if not approved_sessions:
                print("No approved sessions found")
                return 0

            print(f"Found {len(approved_sessions)} approved session(s)")

            for session in approved_sessions:
                self.process_session(str(session.id))

        return self.processed_count

    def run_continuous(self, poll_interval: int = 5):
        """
        Run continuously, polling for approved sessions.

        Args:
            poll_interval: Seconds to wait between polls
        """
        print(f"\n[Planner Worker] Running in continuous mode (poll every {poll_interval}s)")
        print("Press Ctrl+C to stop")

        try:
            while True:
                with get_db_context() as db:
                    approved_sessions = list_sessions(
                        db,
                        limit=10,
                        status=SessionStatus.APPROVED
                    )

                    if approved_sessions:
                        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Found {len(approved_sessions)} session(s)")

                        for session in approved_sessions:
                            self.process_session(str(session.id))
                    else:
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] No sessions to process")

                time.sleep(poll_interval)

        except KeyboardInterrupt:
            print("\n\nStopping worker...")
            print(f"Total sessions processed: {self.processed_count}")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Planner worker for orchestrator")

    parser.add_argument(
        "--once",
        action="store_true",
        help="Process approved sessions once and exit"
    )

    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Run continuously, polling for sessions"
    )

    parser.add_argument(
        "--poll-interval",
        type=int,
        default=5,
        help="Polling interval in seconds (default: 5)"
    )

    parser.add_argument(
        "--provider",
        type=str,
        default="local",
        choices=["local", "openai", "anthropic"],
        help="Model provider to use (default: local)"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Don't update database, just simulate"
    )

    args = parser.parse_args()

    # Validate mode
    if not args.once and not args.continuous:
        print("Error: Must specify either --once or --continuous")
        parser.print_help()
        sys.exit(1)

    # Create worker
    worker = PlannerWorker(provider=args.provider, dry_run=args.dry_run)

    # Run
    if args.once:
        count = worker.run_once()
        print(f"\nProcessed {count} session(s)")
        sys.exit(0 if count > 0 else 1)
    else:
        worker.run_continuous(poll_interval=args.poll_interval)


if __name__ == "__main__":
    main()
