import os
import uuid
import asyncio
import json
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, Field, ValidationError
from celery.result import AsyncResult
import time
from collections import defaultdict
from typing import DefaultDict

from backend.app.config import settings

app = FastAPI(
    title="Hybrid AI Lab API",
    description="Multi-agent workflow orchestration platform",
    version="0.1.0"
)

# Configure CORS from settings
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Simple in-memory rate limiter (use Redis in production)
class RateLimiter:
    """
    Simple in-memory rate limiter.

    For production, use Redis-based rate limiting with sliding window.
    """

    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.requests: DefaultDict[str, list] = defaultdict(list)

    def is_allowed(self, client_id: str) -> bool:
        """Check if request is allowed for client."""
        now = time.time()
        minute_ago = now - 60

        # Clean old requests
        self.requests[client_id] = [
            req_time for req_time in self.requests[client_id]
            if req_time > minute_ago
        ]

        # Check rate
        if len(self.requests[client_id]) >= self.requests_per_minute:
            return False

        self.requests[client_id].append(now)
        return True


# Use higher limit for testing/development
rate_limiter = RateLimiter(requests_per_minute=1000)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Rate limiting middleware."""
    # Skip rate limiting for health check
    if request.url.path == "/health":
        return await call_next(request)

    # Get client identifier (IP address)
    client_ip = request.client.host if request.client else "unknown"

    if not rate_limiter.is_allowed(client_ip):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "detail": "Rate limit exceeded. Please try again later.",
                "retry_after": 60
            }
        )

    response = await call_next(request)
    return response


@app.exception_handler(ValidationError)
async def validation_exception_handler(request: Request, exc: ValidationError):
    """Handle Pydantic validation errors."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": exc.errors()}
    )

# Import Celery app and run store
try:
    from workers.tasks import run_writer_team_task
    CELERY_AVAILABLE = True
except ImportError:
    CELERY_AVAILABLE = False
    run_writer_team_task = None

from backend.app.run_store import run_store, RunStatus


# Request/Response models
class RunInput(BaseModel):
    """Input model for creating a run."""
    topic: str = Field(..., description="Topic to research and write about")
    num_facts: Optional[int] = Field(3, description="Number of facts to generate", ge=1, le=10)
    style: Optional[str] = Field("creative", description="Writing style")


class RunResponse(BaseModel):
    """Response model for run creation."""
    run_id: str
    status: str
    message: str


class RunStatusResponse(BaseModel):
    """Response model for run status."""
    run_id: str
    task_id: str
    status: str
    input: dict
    result: Optional[dict] = None
    error: Optional[str] = None
    feedback: Optional[list] = []
    revisions: Optional[list] = []
    parent_run_id: Optional[str] = None
    created_at: str
    updated_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


class FeedbackInput(BaseModel):
    """Input model for submitting feedback on a run."""
    rating: Optional[int] = Field(None, description="Rating from 1-5", ge=1, le=5)
    comments: Optional[str] = Field(None, description="Textual feedback comments")
    issues: Optional[list[str]] = Field(None, description="List of specific issues found")
    suggestions: Optional[list[str]] = Field(None, description="List of improvement suggestions")
    revision_requested: bool = Field(False, description="Whether to trigger a revision")
    revision_instructions: Optional[str] = Field(None, description="Instructions for revision")


class FeedbackResponse(BaseModel):
    """Response model for feedback submission."""
    run_id: str
    message: str
    feedback_added: bool
    revision_run_id: Optional[str] = None


# Background task to update run status from Celery
async def update_run_status_from_celery(run_id: str, task_id: str):
    """
    Background task to poll Celery and update run status.

    Args:
        run_id: Run identifier
        task_id: Celery task identifier
    """
    if not CELERY_AVAILABLE:
        return

    try:
        # Get Celery task result
        task_result = AsyncResult(task_id, app=run_writer_team_task.app)

        # Update based on task state
        if task_result.state == 'PENDING':
            run_store.update_run_status(run_id, RunStatus.PENDING)
        elif task_result.state == 'PROCESSING':
            run_store.update_run_status(run_id, RunStatus.PROCESSING)
        elif task_result.state == 'SUCCESS':
            result = task_result.result
            run_store.update_run_status(run_id, RunStatus.SUCCESS, result=result)
        elif task_result.state == 'FAILURE':
            error = str(task_result.info)
            run_store.update_run_status(run_id, RunStatus.FAILURE, error=error)

    except Exception as e:
        # Log error but don't fail the request
        print(f"Error updating run status: {e}")


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "Hybrid AI Lab API"}


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"ok": True}


@app.get("/api/v1/runs")
async def list_runs(limit: int = 100, offset: int = 0):
    """
    List all runs.

    Args:
        limit: Maximum number of runs to return (default: 100)
        offset: Number of runs to skip (default: 0)

    Returns:
        List of runs with their status and metadata
    """
    runs = run_store.list_runs(limit=limit, offset=offset)
    return {
        "runs": runs,
        "count": len(runs),
        "limit": limit,
        "offset": offset
    }


@app.post("/api/v1/runs", response_model=RunResponse)
async def create_run(
    run_input: RunInput,
    background_tasks: BackgroundTasks
):
    """
    Create a new run by enqueuing a Celery task.

    This endpoint enqueues a writer team task that will:
    1. Research the given topic using ResearcherAgent
    2. Write a story draft using WriterAgent
    3. Return the draft, facts, and logs

    Args:
        run_input: Run input parameters (topic, num_facts, style)

    Returns:
        Run ID and status information

    Example:
        POST /api/v1/runs
        {
            "topic": "space exploration",
            "num_facts": 5,
            "style": "sci-fi"
        }
    """
    if not CELERY_AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail="Celery is not available. Please ensure Redis and Celery workers are running."
        )

    # Generate unique run ID
    run_id = f"run-{uuid.uuid4().hex[:12]}"

    # Prepare task input
    task_input = run_input.model_dump()

    # Enqueue Celery task
    task = run_writer_team_task.delay(task_input)

    # Store run metadata
    run_store.create_run(
        run_id=run_id,
        task_id=task.id,
        input_data=task_input
    )

    # Schedule background task to update status
    background_tasks.add_task(update_run_status_from_celery, run_id, task.id)

    return RunResponse(
        run_id=run_id,
        status="pending",
        message=f"Run created successfully. Task ID: {task.id}"
    )


@app.get("/api/v1/runs/{run_id}", response_model=RunStatusResponse)
async def get_run_status(run_id: str, background_tasks: BackgroundTasks):
    """
    Get run status and results.

    This endpoint returns the current status of a run, including:
    - Status (pending, processing, success, failure)
    - Input parameters
    - Results (if completed successfully)
    - Error message (if failed)
    - Timestamps

    Args:
        run_id: Run identifier

    Returns:
        Run status and results

    Example:
        GET /api/v1/runs/run-abc123
    """
    run = run_store.get_run(run_id)

    if not run:
        raise HTTPException(
            status_code=404,
            detail=f"Run {run_id} not found"
        )

    # Schedule background task to refresh status from Celery
    if run["status"] in [RunStatus.PENDING, RunStatus.PROCESSING]:
        background_tasks.add_task(
            update_run_status_from_celery,
            run_id,
            run["task_id"]
        )

    return RunStatusResponse(**run)


@app.get("/api/v1/runs/{run_id}/result")
async def get_run_result(run_id: str):
    """
    Get only the result of a completed run.

    Args:
        run_id: Run identifier

    Returns:
        Run result (draft, facts, logs, metadata)
    """
    run = run_store.get_run(run_id)

    if not run:
        raise HTTPException(
            status_code=404,
            detail=f"Run {run_id} not found"
        )

    if run["status"] != RunStatus.SUCCESS:
        raise HTTPException(
            status_code=400,
            detail=f"Run is not completed successfully. Current status: {run['status']}"
        )

    return run["result"]


@app.delete("/api/v1/runs/{run_id}")
async def delete_run(run_id: str):
    """
    Delete a run.

    Args:
        run_id: Run identifier

    Returns:
        Deletion confirmation
    """
    success = run_store.delete_run(run_id)

    if not success:
        raise HTTPException(
            status_code=404,
            detail=f"Run {run_id} not found"
        )

    return {"message": f"Run {run_id} deleted successfully"}


@app.get("/api/v1/stats")
async def get_stats():
    """
    Get run statistics.

    Returns:
        Statistics about runs (total, by status, etc.)
    """
    return run_store.get_stats()


@app.get("/api/v1/runs/{run_id}/stream")
async def stream_run_status(run_id: str):
    """
    Stream run status updates via Server-Sent Events (SSE).

    This endpoint provides real-time updates about run status, including:
    - Status changes (pending → processing → success/failure)
    - Log entries as they become available
    - Final result when complete

    Args:
        run_id: Run identifier

    Returns:
        SSE stream with status updates

    Example:
        const eventSource = new EventSource(`/api/v1/runs/${runId}/stream`);
        eventSource.onmessage = (event) => {
            const data = JSON.parse(event.data);
            console.log(data);
        };
    """
    async def event_generator():
        """Generate SSE events for run status updates."""
        run = run_store.get_run(run_id)

        if not run:
            yield f"data: {json.dumps({'error': 'Run not found', 'run_id': run_id})}\n\n"
            return

        # Send initial status
        yield f"data: {json.dumps({'type': 'status', 'status': run['status'], 'run_id': run_id})}\n\n"

        # Poll for updates until run completes
        max_iterations = 300  # 5 minutes (300 * 1 second)
        iteration = 0

        while iteration < max_iterations:
            run = run_store.get_run(run_id)

            if not run:
                yield f"data: {json.dumps({'type': 'error', 'message': 'Run disappeared'})}\n\n"
                break

            # Send status update
            yield f"data: {json.dumps({'type': 'status', 'status': run['status'], 'run_id': run_id})}\n\n"

            # If run has logs in result, stream them
            if run.get('result') and run['result'].get('logs'):
                for log in run['result']['logs']:
                    yield f"data: {json.dumps({'type': 'log', 'message': log})}\n\n"

            # If completed, send final result and close
            if run['status'] in [RunStatus.SUCCESS, RunStatus.FAILURE]:
                if run['status'] == RunStatus.SUCCESS:
                    yield f"data: {json.dumps({'type': 'result', 'data': run['result']})}\n\n"
                else:
                    yield f"data: {json.dumps({'type': 'error', 'message': run.get('error', 'Unknown error')})}\n\n"

                yield f"data: {json.dumps({'type': 'complete', 'status': run['status']})}\n\n"
                break

            # Wait before next poll
            await asyncio.sleep(1)
            iteration += 1

        if iteration >= max_iterations:
            yield f"data: {json.dumps({'type': 'timeout', 'message': 'Stream timeout after 5 minutes'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        }
    )


@app.post("/api/v1/runs/{run_id}/feedback", response_model=FeedbackResponse)
async def submit_feedback(
    run_id: str,
    feedback: FeedbackInput,
    background_tasks: BackgroundTasks
):
    """
    Submit feedback for a run and optionally trigger a revision.

    This endpoint allows users to provide structured feedback on run results:
    - Rate the output (1-5 stars)
    - Provide textual comments
    - List specific issues
    - Suggest improvements
    - Request a revision with instructions

    If revision_requested=True, a new run will be created with the original
    input plus the feedback/instructions, allowing the WriterAgent to revise
    the output based on user feedback.

    Args:
        run_id: Run identifier
        feedback: Structured feedback data

    Returns:
        Feedback submission confirmation with optional revision run ID

    Example:
        POST /api/v1/runs/run-abc123/feedback
        {
            "rating": 3,
            "comments": "Good start but needs more detail",
            "issues": ["Too brief", "Missing examples"],
            "suggestions": ["Add more concrete examples", "Expand on key points"],
            "revision_requested": true,
            "revision_instructions": "Please expand the article with more examples and details"
        }
    """
    # Check if run exists
    run = run_store.get_run(run_id)
    if not run:
        raise HTTPException(
            status_code=404,
            detail=f"Run {run_id} not found"
        )

    # Only allow feedback on completed runs
    if run["status"] != RunStatus.SUCCESS:
        raise HTTPException(
            status_code=400,
            detail=f"Can only provide feedback on successfully completed runs. Current status: {run['status']}"
        )

    # Prepare feedback data
    feedback_data = feedback.model_dump()
    feedback_data["timestamp"] = datetime.utcnow().isoformat()

    # Add feedback to run
    success = run_store.add_feedback(run_id, feedback_data)
    if not success:
        raise HTTPException(
            status_code=500,
            detail="Failed to add feedback"
        )

    revision_run_id = None

    # If revision requested, create a new run with feedback context
    if feedback.revision_requested:
        # Prepare revision input
        original_input = run["input"]
        revision_input = original_input.copy()

        # Add feedback context to the input
        revision_context = {
            "is_revision": True,
            "original_run_id": run_id,
            "original_draft": run["result"].get("draft") if run.get("result") else None,
            "feedback": {
                "rating": feedback.rating,
                "comments": feedback.comments,
                "issues": feedback.issues,
                "suggestions": feedback.suggestions,
                "revision_instructions": feedback.revision_instructions
            }
        }

        # For now, add revision instructions to the topic
        if feedback.revision_instructions:
            revision_input["topic"] = f"{original_input['topic']} (Revision: {feedback.revision_instructions})"

        # Create revision run
        revision_run_id = f"run-{uuid.uuid4().hex[:12]}"

        if CELERY_AVAILABLE:
            # Enqueue Celery task for revision
            task = run_writer_team_task.delay(revision_input)

            # Store revision run
            run_store.create_run(
                run_id=revision_run_id,
                task_id=task.id,
                input_data=revision_input
            )

            # Link revision to parent
            run_store.add_revision(run_id, revision_run_id)

            # Schedule background task to update status
            background_tasks.add_task(update_run_status_from_celery, revision_run_id, task.id)
        else:
            # Create placeholder revision run (Celery not available)
            run_store.create_run(
                run_id=revision_run_id,
                task_id="no-celery",
                input_data=revision_input
            )
            run_store.add_revision(run_id, revision_run_id)
            run_store.update_run_status(
                revision_run_id,
                RunStatus.FAILURE,
                error="Celery not available for revision"
            )

    message = "Feedback submitted successfully"
    if revision_run_id:
        message += f". Revision run created: {revision_run_id}"

    return FeedbackResponse(
        run_id=run_id,
        message=message,
        feedback_added=True,
        revision_run_id=revision_run_id
    )
