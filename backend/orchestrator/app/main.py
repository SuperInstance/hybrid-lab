"""
Main FastAPI application for orchestrator service.

Endpoints:
- POST /action: Create a new session
- GET /session/{id}: Get session details
- POST /session/{id}/approve: Approve session for execution
- WebSocket /ws/session/{id}/events: Stream session events

Run with: uvicorn app.main:app --reload
"""

import asyncio
import json
from datetime import datetime
from typing import Optional, Dict
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session as DBSession

from app import crud
from app.config import settings
from app.db import get_db, init_db, check_db_connection
from app.models import (
    ActionRequest,
    ActionResponse,
    SessionResponse,
    ApproveRequest,
    ApproveResponse,
    SessionStatus
)

# Create FastAPI app
app = FastAPI(
    title="Orchestrator API",
    description="Multi-agent workflow orchestration platform",
    version="1.0.0"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize database on startup."""
    print("Initializing database...")
    init_db()
    print("Database initialized!")

    if check_db_connection():
        print("✓ Database connection healthy")
    else:
        print("✗ Database connection failed")


# WebSocket connection manager
class ConnectionManager:
    """Manage WebSocket connections for session events."""

    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, session_id: str, websocket: WebSocket):
        """Connect a WebSocket to a session."""
        await websocket.accept()

        if session_id not in self.active_connections:
            self.active_connections[session_id] = []

        self.active_connections[session_id].append(websocket)
        print(f"WebSocket connected to session {session_id}")

    def disconnect(self, session_id: str, websocket: WebSocket):
        """Disconnect a WebSocket from a session."""
        if session_id in self.active_connections:
            self.active_connections[session_id].remove(websocket)

            if not self.active_connections[session_id]:
                del self.active_connections[session_id]

        print(f"WebSocket disconnected from session {session_id}")

    async def send_event(self, session_id: str, event: dict):
        """Send an event to all connected WebSockets for a session."""
        if session_id in self.active_connections:
            disconnected = []

            for connection in self.active_connections[session_id]:
                try:
                    await connection.send_json(event)
                except Exception as e:
                    print(f"Error sending to WebSocket: {e}")
                    disconnected.append(connection)

            # Remove disconnected sockets
            for conn in disconnected:
                self.disconnect(session_id, conn)

    async def broadcast_status(self, session_id: str, status: str, message: Optional[str] = None):
        """Broadcast a status update to all connected clients."""
        event = {
            "type": "status",
            "session_id": session_id,
            "status": status,
            "message": message,
            "timestamp": datetime.now().isoformat()
        }
        await self.send_event(session_id, event)

    async def broadcast_log(self, session_id: str, log_message: str):
        """Broadcast a log message to all connected clients."""
        event = {
            "type": "log",
            "session_id": session_id,
            "message": log_message,
            "timestamp": datetime.now().isoformat()
        }
        await self.send_event(session_id, event)


# Global connection manager
manager = ConnectionManager()


# Background task functions

async def run_planner_for_session(session_id: str, db: DBSession):
    """
    Background task to run planner worker for a session.

    Args:
        session_id: Session UUID
        db: Database session
    """
    from app.adapters.model_adapter import ModelAdapter
    from prompts.planner_prompt import render_planner_prompt

    try:
        # Get session
        session = crud.get_session(db, session_id)

        if not session:
            await manager.broadcast_log(session_id, "[Planner] Error: Session not found")
            return

        # Broadcast start
        await manager.broadcast_status(session_id, "processing", "Starting planner...")
        await manager.broadcast_log(session_id, f"[Planner] Analyzing task: {session.title}")

        # Update status to processing
        crud.update_session_status(db, session_id, SessionStatus.PROCESSING)

        # Generate prompt
        prompt = render_planner_prompt(session)
        await manager.broadcast_log(session_id, f"[Planner] Generated prompt ({len(prompt)} chars)")

        # Call model adapter
        adapter = ModelAdapter(provider=session.model_hint or "local")
        await manager.broadcast_log(session_id, f"[Planner] Calling {adapter.provider} model...")

        response = adapter.send(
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
            await manager.broadcast_log(session_id, f"[Planner] Error: {response['error']}")
            crud.update_session_status(
                db,
                session_id,
                SessionStatus.FAILED,
                output_json={"error": response["error"]}
            )
            await manager.broadcast_status(session_id, "failed", f"Planner failed: {response['error']}")
            return

        # Parse output
        plan_text = response.get("text", "")
        output = {
            "plan_text": plan_text,
            "model": response.get("model"),
            "provider": response.get("provider"),
            "usage": response.get("usage", {}),
            "timestamp": response.get("timestamp", datetime.now().isoformat()),
            "plan_steps": _extract_steps(plan_text),
            "confidence": 0.8,
            "rationale": plan_text[:500]
        }

        # Store result
        crud.update_session_status(
            db,
            session_id,
            SessionStatus.COMPLETED,
            output_json=output,
            actual_cost=response.get("cost", 0.0)
        )

        # Broadcast completion
        steps_count = len(output["plan_steps"])
        await manager.broadcast_log(session_id, f"[Planner] Generated plan with {steps_count} steps")
        await manager.broadcast_log(session_id, f"[Planner] Cost: ${response.get('cost', 0.0):.4f}")
        await manager.broadcast_status(session_id, "completed", "Planning complete!")

    except Exception as e:
        await manager.broadcast_log(session_id, f"[Planner] Exception: {str(e)}")
        crud.update_session_status(
            db,
            session_id,
            SessionStatus.FAILED,
            output_json={"error": str(e)}
        )
        await manager.broadcast_status(session_id, "failed", f"Planner failed: {str(e)}")


async def run_executor_for_session(session_id: str, db: DBSession):
    """
    Background task to run executor worker for a session.

    Args:
        session_id: Session UUID
        db: Database session
    """
    import os
    import subprocess
    import tempfile
    from app.adapters.model_adapter import ModelAdapter
    from prompts.executor_prompt import render_executor_prompt

    try:
        # Get session
        session = crud.get_session(db, session_id)

        if not session:
            await manager.broadcast_log(session_id, "[Executor] Error: Session not found")
            return

        # Check if planner completed
        if not session.output_json or "plan_steps" not in session.output_json:
            await manager.broadcast_log(session_id, "[Executor] Error: No plan_steps found")
            return

        # Broadcast start
        await manager.broadcast_status(session_id, "processing", "Starting executor...")
        await manager.broadcast_log(session_id, f"[Executor] Implementing: {session.title}")
        await manager.broadcast_log(session_id, f"[Executor] Plan has {len(session.output_json['plan_steps'])} steps")

        # Update status to processing
        crud.update_session_status(db, session_id, SessionStatus.PROCESSING)

        # [1/4] Generate patches
        await manager.broadcast_log(session_id, "[Executor] [1/4] Generating code patches...")

        prompt = render_executor_prompt(session)
        await manager.broadcast_log(session_id, f"[Executor] Generated prompt ({len(prompt)} chars)")

        adapter = ModelAdapter(provider=session.model_hint or "local")
        await manager.broadcast_log(session_id, f"[Executor] Calling {adapter.provider} model...")

        response = adapter.send(
            prompt=prompt,
            context={
                "session_id": session_id,
                "task_type": "code_generation",
                "title": session.title,
                "plan_steps": session.output_json.get("plan_steps", [])
            },
            model_hint=session.model_hint
        )

        if "error" in response:
            await manager.broadcast_log(session_id, f"[Executor] Error: {response['error']}")
            crud.update_session_status(
                db,
                session_id,
                SessionStatus.FAILED,
                output_json={**session.output_json, "executor_error": response["error"]}
            )
            await manager.broadcast_status(session_id, "failed", f"Executor failed: {response['error']}")
            return

        # Parse patches
        patches = _parse_patches_from_response(response.get("text", ""))
        await manager.broadcast_log(session_id, f"[Executor] Generated {len(patches)} patch(es)")

        # [2/4] Create git sandbox
        await manager.broadcast_log(session_id, "[Executor] [2/4] Creating git sandbox...")

        workspace_dir = tempfile.mkdtemp(prefix="executor_ws_")
        sandbox_path = os.path.join(workspace_dir, f"session_{session_id}")
        os.makedirs(sandbox_path, exist_ok=True)

        # Init git
        subprocess.run(["git", "init"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "executor@hybrid-lab.local"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Executor Worker"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "commit", "--allow-empty", "-m", "Initial commit"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "checkout", "-b", f"executor-{session_id[:8]}"], cwd=sandbox_path, check=True, capture_output=True)

        await manager.broadcast_log(session_id, f"[Executor] Sandbox: {sandbox_path}")

        # [3/4] Apply patches
        await manager.broadcast_log(session_id, "[Executor] [3/4] Applying patches...")

        applied_count = 0
        for patch in patches:
            file_path = patch["file_path"]
            content = patch["content"]

            # Create parent dirs
            full_path = os.path.join(sandbox_path, file_path)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)

            # Write file
            with open(full_path, 'w') as f:
                f.write(content)

            # Git add
            subprocess.run(["git", "add", file_path], cwd=sandbox_path, check=True, capture_output=True)
            applied_count += 1

        if applied_count > 0:
            subprocess.run(["git", "commit", "-m", f"Apply {applied_count} patch(es)"], cwd=sandbox_path, check=True, capture_output=True)

        await manager.broadcast_log(session_id, f"[Executor] Applied {applied_count} patch(es)")

        # [4/4] Run tests
        await manager.broadcast_log(session_id, "[Executor] [4/4] Running tests...")

        test_result = {"status": "skipped", "passed": 0, "failed": 0}

        pytest_path = os.path.join(sandbox_path, "tests")
        if os.path.exists(pytest_path):
            try:
                result = subprocess.run(
                    ["pytest", "tests", "-v", "--tb=short"],
                    cwd=sandbox_path,
                    capture_output=True,
                    text=True,
                    timeout=60
                )

                passed = result.stdout.count(" PASSED")
                failed = result.stdout.count(" FAILED")

                test_result = {
                    "status": "passed" if result.returncode == 0 else "failed",
                    "passed": passed,
                    "failed": failed,
                    "output": result.stdout[-1000:],
                    "returncode": result.returncode
                }

            except subprocess.TimeoutExpired:
                test_result = {"status": "timeout", "passed": 0, "failed": 0}
            except Exception as e:
                test_result = {"status": "error", "message": str(e), "passed": 0, "failed": 0}
        else:
            await manager.broadcast_log(session_id, "[Executor] No tests directory found, skipping tests")

        await manager.broadcast_log(session_id, f"[Executor] Tests: {test_result['status']}")
        await manager.broadcast_log(session_id, f"[Executor] Passed: {test_result.get('passed', 0)}, Failed: {test_result.get('failed', 0)}")

        # Store final result
        final_output = {
            **session.output_json,
            "executor_result": {
                "patches": patches,
                "applied_count": applied_count,
                "test_result": test_result,
                "sandbox_path": sandbox_path,
                "timestamp": datetime.now().isoformat()
            }
        }

        final_status = SessionStatus.COMPLETED if test_result["status"] in ["passed", "skipped"] else SessionStatus.FAILED

        crud.update_session_status(db, session_id, final_status, output_json=final_output)

        # Broadcast completion
        await manager.broadcast_log(session_id, f"[Executor] Execution complete!")
        await manager.broadcast_status(session_id, final_status.value, f"Execution {final_status.value}")

    except Exception as e:
        await manager.broadcast_log(session_id, f"[Executor] Exception: {str(e)}")
        crud.update_session_status(
            db,
            session_id,
            SessionStatus.FAILED,
            output_json={**session.output_json, "executor_error": str(e)}
        )
        await manager.broadcast_status(session_id, "failed", f"Executor failed: {str(e)}")


async def run_refinement_for_session(session_id: str, db: DBSession, iteration: int):
    """
    Background task to run refinement worker for a session.

    Args:
        session_id: Session UUID
        db: Database session
        iteration: Current refinement iteration number
    """
    import os
    import subprocess
    import tempfile
    from app.adapters.model_adapter import ModelAdapter
    from prompts.executor_prompt import render_patch_refinement_prompt

    try:
        # Get session
        session = crud.get_session(db, session_id)

        if not session:
            await manager.broadcast_log(session_id, "[Refinement] Error: Session not found")
            return

        # Check executor result
        if not session.output_json or "executor_result" not in session.output_json:
            await manager.broadcast_log(session_id, "[Refinement] Error: No executor_result found")
            return

        executor_result = session.output_json["executor_result"]
        test_result = executor_result.get("test_result", {})

        # Broadcast start
        await manager.broadcast_status(session_id, "processing", "Starting refinement...")
        await manager.broadcast_log(session_id, f"[Refinement] Iteration {iteration}/3")
        await manager.broadcast_log(session_id, f"[Refinement] Analyzing test failures...")

        # Update status to processing
        crud.update_session_status(db, session_id, SessionStatus.PROCESSING)

        # [1/4] Extract test failures
        failures = _extract_test_failures(test_result)
        await manager.broadcast_log(session_id, f"[Refinement] Extracted {len(failures)} failure(s)")

        # [2/4] Generate refined patches
        await manager.broadcast_log(session_id, "[Refinement] [1/4] Generating refined patches...")

        prompt = render_patch_refinement_prompt(
            session,
            previous_patches=executor_result.get("patches", []),
            test_failures=failures
        )
        await manager.broadcast_log(session_id, f"[Refinement] Generated prompt ({len(prompt)} chars)")

        adapter = ModelAdapter(provider=session.model_hint or "local")
        await manager.broadcast_log(session_id, f"[Refinement] Calling {adapter.provider} model...")

        response = adapter.send(
            prompt=prompt,
            context={
                "session_id": session_id,
                "task_type": "refinement",
                "title": session.title,
                "iteration": iteration
            },
            model_hint=session.model_hint
        )

        if "error" in response:
            await manager.broadcast_log(session_id, f"[Refinement] Error: {response['error']}")
            _record_failed_refinement(db, session, iteration, response["error"])
            await manager.broadcast_status(session_id, "failed", f"Refinement failed: {response['error']}")
            return

        # Parse patches
        patches = _parse_patches_from_response(response.get("text", ""))
        await manager.broadcast_log(session_id, f"[Refinement] Generated {len(patches)} refined patch(es)")

        # [3/4] Create git sandbox
        await manager.broadcast_log(session_id, "[Refinement] [2/4] Creating git sandbox...")

        workspace_dir = tempfile.mkdtemp(prefix="refine_ws_")
        sandbox_path = os.path.join(workspace_dir, f"session_{session_id}_iter{iteration}")
        os.makedirs(sandbox_path, exist_ok=True)

        # Init git
        subprocess.run(["git", "init"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "refinement@hybrid-lab.local"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Refinement Worker"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "commit", "--allow-empty", "-m", "Initial commit"], cwd=sandbox_path, check=True, capture_output=True)
        subprocess.run(["git", "checkout", "-b", f"refinement-{session_id[:8]}-iter{iteration}"], cwd=sandbox_path, check=True, capture_output=True)

        await manager.broadcast_log(session_id, f"[Refinement] Sandbox: {sandbox_path}")

        # [4/4] Apply patches
        await manager.broadcast_log(session_id, "[Refinement] [3/4] Applying refined patches...")

        applied_count = 0
        for patch in patches:
            file_path = patch["file_path"]
            content = patch["content"]

            # Create parent dirs
            full_path = os.path.join(sandbox_path, file_path)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)

            # Write file
            with open(full_path, 'w') as f:
                f.write(content)

            # Git add
            subprocess.run(["git", "add", file_path], cwd=sandbox_path, check=True, capture_output=True)
            applied_count += 1

        if applied_count > 0:
            subprocess.run(["git", "commit", "-m", f"Refinement iteration {iteration}: Apply {applied_count} patch(es)"], cwd=sandbox_path, check=True, capture_output=True)

        await manager.broadcast_log(session_id, f"[Refinement] Applied {applied_count} refined patch(es)")

        # Run tests
        await manager.broadcast_log(session_id, "[Refinement] [4/4] Running tests...")

        new_test_result = {"status": "skipped", "passed": 0, "failed": 0}

        pytest_path = os.path.join(sandbox_path, "tests")
        if os.path.exists(pytest_path):
            try:
                result = subprocess.run(
                    ["pytest", "tests", "-v", "--tb=short"],
                    cwd=sandbox_path,
                    capture_output=True,
                    text=True,
                    timeout=60
                )

                passed = result.stdout.count(" PASSED")
                failed = result.stdout.count(" FAILED")

                new_test_result = {
                    "status": "passed" if result.returncode == 0 else "failed",
                    "passed": passed,
                    "failed": failed,
                    "output": result.stdout[-1000:],
                    "returncode": result.returncode
                }

            except subprocess.TimeoutExpired:
                new_test_result = {"status": "timeout", "passed": 0, "failed": 0}
            except Exception as e:
                new_test_result = {"status": "error", "message": str(e), "passed": 0, "failed": 0}
        else:
            await manager.broadcast_log(session_id, "[Refinement] No tests directory found, skipping tests")

        await manager.broadcast_log(session_id, f"[Refinement] Tests: {new_test_result['status']}")
        await manager.broadcast_log(session_id, f"[Refinement] Passed: {new_test_result.get('passed', 0)}, Failed: {new_test_result.get('failed', 0)}")

        # Store refinement iteration
        _record_refinement_iteration(db, session, iteration, patches, new_test_result, sandbox_path, failures)

        # Update final status
        if new_test_result["status"] in ["passed", "skipped"]:
            crud.update_session_status(db, session_id, SessionStatus.COMPLETED)
            await manager.broadcast_log(session_id, f"[Refinement] Refinement successful!")
            await manager.broadcast_status(session_id, "completed", "Refinement succeeded!")
        else:
            crud.update_session_status(db, session_id, SessionStatus.FAILED)
            await manager.broadcast_log(session_id, f"[Refinement] Still has failures, may need more iterations")
            await manager.broadcast_status(session_id, "failed", "Refinement failed, more iterations may be needed")

    except Exception as e:
        await manager.broadcast_log(session_id, f"[Refinement] Exception: {str(e)}")
        _record_failed_refinement(db, session, iteration, str(e))
        await manager.broadcast_status(session_id, "failed", f"Refinement failed: {str(e)}")


def _extract_test_failures(test_result: Dict) -> list[str]:
    """Extract failure messages from test result."""
    failures = []
    output = test_result.get("output", "")

    # Parse pytest output for failures
    lines = output.split('\n')
    collecting_failure = False
    current_failure = []

    for line in lines:
        # Detect FAILED line
        if " FAILED " in line:
            if current_failure:
                failures.append('\n'.join(current_failure))
            current_failure = [line]
            collecting_failure = True

        # Collect failure details
        elif collecting_failure:
            if line.strip().startswith("___") or line.strip().startswith("==="):
                # End of failure block
                if current_failure:
                    failures.append('\n'.join(current_failure))
                current_failure = []
                collecting_failure = False
            else:
                current_failure.append(line)

    # Add last failure
    if current_failure:
        failures.append('\n'.join(current_failure))

    # If no structured failures found, return generic message
    if not failures:
        failures = [f"Tests failed with {test_result.get('failed', 0)} failure(s). See test output for details."]

    return failures


def _record_refinement_iteration(db, session, iteration: int, patches: list[dict], test_result: dict, sandbox_path: str, failures: list[str]):
    """Record refinement iteration in session.output_json."""
    output = session.output_json or {}

    if "refinement_iterations" not in output:
        output["refinement_iterations"] = []

    output["refinement_iterations"].append({
        "iteration": iteration,
        "patches": patches,
        "test_result": test_result,
        "sandbox_path": sandbox_path,
        "previous_failures": failures,
        "timestamp": datetime.now().isoformat()
    })

    session.output_json = output
    db.commit()


def _record_failed_refinement(db, session, iteration: int, error: str):
    """Record failed refinement attempt."""
    output = session.output_json or {}

    if "refinement_iterations" not in output:
        output["refinement_iterations"] = []

    output["refinement_iterations"].append({
        "iteration": iteration,
        "error": error,
        "timestamp": datetime.now().isoformat()
    })

    session.output_json = output
    crud.update_session_status(db, str(session.id), SessionStatus.FAILED, output_json=output)


def _parse_patches_from_response(text: str) -> list[dict]:
    """Extract patches from LLM response."""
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
                    "action": "create"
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


def _extract_steps(text: str) -> list[str]:
    """Extract numbered steps from plan text."""
    steps = []
    lines = text.split('\n')

    for line in lines:
        line = line.strip()
        # Look for numbered steps
        if any(line.startswith(f"{i}.") or line.startswith(f"{i})") for i in range(1, 20)):
            step = line.split('.', 1)[-1].split(')', 1)[-1].strip()
            if step:
                steps.append(step)

    return steps if steps else ["Plan generated (see plan_text for details)"]


# Endpoints

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Orchestrator API",
        "version": "1.0.0",
        "endpoints": {
            "POST /action": "Create a new session",
            "GET /session/{id}": "Get session details",
            "POST /session/{id}/approve": "Approve session",
            "WS /ws/session/{id}/events": "Stream session events"
        }
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    db_healthy = check_db_connection()

    return {
        "ok": db_healthy,
        "database": "healthy" if db_healthy else "unhealthy",
        "timestamp": datetime.now().isoformat()
    }


@app.post("/action", response_model=ActionResponse, status_code=status.HTTP_201_CREATED)
async def create_action(
    request: ActionRequest,
    db: DBSession = Depends(get_db)
):
    """
    Create a new orchestrator session.

    Accepts a task description and creates a session with status "created".
    Returns the session ID for tracking.
    """
    session = crud.create_session(
        db=db,
        title=request.title,
        description=request.description,
        model_hint=request.model_hint,
        allowed_files=request.allowed_files,
        max_patch_size=request.max_patch_size
    )

    # Broadcast creation event to WebSocket clients
    await manager.broadcast_status(
        str(session.id),
        "created",
        f"Session created: {request.title}"
    )

    return ActionResponse(
        session_id=str(session.id),
        status=session.status.value,
        message=f"Session created successfully: {session.title}"
    )


@app.get("/session/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: str,
    db: DBSession = Depends(get_db)
):
    """
    Get session details by ID.

    Returns the complete session state including prompts, outputs, costs, etc.
    """
    session = crud.get_session(db, session_id)

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found"
        )

    return SessionResponse(
        id=str(session.id),
        status=session.status.value,
        title=session.title,
        description=session.description,
        model_hint=session.model_hint,
        allowed_files=session.allowed_files,
        prompt=session.prompt,
        output_json=session.output_json,
        cost_estimate=session.cost_estimate or 0.0,
        actual_cost=session.actual_cost,
        approved=session.approved,
        created_at=session.created_at.isoformat(),
        updated_at=session.updated_at.isoformat() if session.updated_at else session.created_at.isoformat()
    )


@app.post("/session/{session_id}/approve", response_model=ApproveResponse)
async def approve_session(
    session_id: str,
    request: ApproveRequest,
    background_tasks: BackgroundTasks,
    db: DBSession = Depends(get_db)
):
    """
    Approve a session for execution.

    Sets session.approved = true and enqueues it for processing.
    """
    session = crud.approve_session(
        db=db,
        session_id=session_id,
        approved_by=request.approved_by
    )

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found"
        )

    # Broadcast approval event
    await manager.broadcast_status(
        session_id,
        "approved",
        f"Session approved by {request.approved_by}"
    )

    await manager.broadcast_log(
        session_id,
        f"[System] Session approved and queued for execution"
    )

    # Trigger planner worker in background
    background_tasks.add_task(
        run_planner_for_session,
        session_id,
        db
    )

    return ApproveResponse(
        session_id=session_id,
        status=session.status.value,
        message="Session approved successfully"
    )


@app.post("/session/{session_id}/execute")
async def execute_session(
    session_id: str,
    background_tasks: BackgroundTasks,
    db: DBSession = Depends(get_db)
):
    """
    Execute a completed planner session.

    Triggers the executor worker to generate and apply code patches.
    """
    session = crud.get_session(db, session_id)

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found"
        )

    # Check if planner completed
    if session.status != SessionStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session must be in 'completed' status (current: {session.status.value})"
        )

    if not session.output_json or "plan_steps" not in session.output_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session has no plan_steps - planner may not have completed successfully"
        )

    # Broadcast execution start
    await manager.broadcast_log(
        session_id,
        "[System] Execution triggered, starting executor worker..."
    )

    # Trigger executor worker in background
    background_tasks.add_task(
        run_executor_for_session,
        session_id,
        db
    )

    return {
        "session_id": session_id,
        "status": "executing",
        "message": "Executor worker started"
    }


@app.post("/session/{session_id}/refine")
async def refine_session(
    session_id: str,
    background_tasks: BackgroundTasks,
    db: DBSession = Depends(get_db)
):
    """
    Refine a failed executor session.

    Analyzes test failures and generates improved patches.
    Can be called multiple times for iterative refinement.
    """
    session = crud.get_session(db, session_id)

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found"
        )

    # Check if executor completed with failures
    if not session.output_json or "executor_result" not in session.output_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session has no executor_result - executor may not have run"
        )

    executor_result = session.output_json["executor_result"]
    test_result = executor_result.get("test_result", {})

    if test_result.get("status") != "failed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Test status is '{test_result.get('status')}', refinement only works on 'failed' status"
        )

    # Check iteration limit
    refinement_iterations = session.output_json.get("refinement_iterations", [])
    max_iterations = 3  # TODO: Make configurable

    if len(refinement_iterations) >= max_iterations:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session has already been refined {len(refinement_iterations)} times (max: {max_iterations})"
        )

    # Broadcast refinement start
    await manager.broadcast_log(
        session_id,
        f"[System] Refinement triggered (iteration {len(refinement_iterations) + 1}/{max_iterations})..."
    )

    # Trigger refinement worker in background
    background_tasks.add_task(
        run_refinement_for_session,
        session_id,
        db,
        len(refinement_iterations) + 1
    )

    return {
        "session_id": session_id,
        "status": "refining",
        "iteration": len(refinement_iterations) + 1,
        "max_iterations": max_iterations,
        "message": "Refinement worker started"
    }


@app.websocket("/ws/session/{session_id}/events")
async def session_events_websocket(
    websocket: WebSocket,
    session_id: str,
    db: DBSession = Depends(get_db)
):
    """
    WebSocket endpoint for streaming session events.

    Clients connect to receive real-time updates about:
    - Status changes
    - Log messages
    - Progress updates
    - Completion/failure notifications

    Example client code:
        const ws = new WebSocket('ws://localhost:8000/ws/session/SESSION_ID/events');
        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            console.log(data.type, data.message);
        };
    """
    # Verify session exists
    session = crud.get_session(db, session_id)

    if not session:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Connect WebSocket
    await manager.connect(session_id, websocket)

    # Send initial connection event
    await websocket.send_json({
        "type": "connected",
        "session_id": session_id,
        "status": session.status.value,
        "message": "Connected to session event stream",
        "timestamp": datetime.now().isoformat()
    })

    try:
        while True:
            # Keep connection alive and listen for client messages
            data = await websocket.receive_text()

            # Echo back for testing
            await websocket.send_json({
                "type": "echo",
                "message": f"Received: {data}",
                "timestamp": datetime.now().isoformat()
            })

    except WebSocketDisconnect:
        manager.disconnect(session_id, websocket)


# CLI helper endpoint for testing
@app.post("/session/{session_id}/emit-event")
async def emit_test_event(
    session_id: str,
    event_type: str = "log",
    message: str = "Test event",
    db: DBSession = Depends(get_db)
):
    """
    Emit a test event to WebSocket clients.

    This is a helper endpoint for testing WebSocket streaming.
    Use with: curl -X POST http://localhost:8000/session/{id}/emit-event?message=Hello
    """
    session = crud.get_session(db, session_id)

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found"
        )

    if event_type == "log":
        await manager.broadcast_log(session_id, message)
    elif event_type == "status":
        await manager.broadcast_status(session_id, "processing", message)
    else:
        await manager.send_event(session_id, {
            "type": event_type,
            "message": message,
            "timestamp": datetime.now().isoformat()
        })

    return {"message": "Event emitted", "session_id": session_id}


# Run with uvicorn
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.API_RELOAD
    )
