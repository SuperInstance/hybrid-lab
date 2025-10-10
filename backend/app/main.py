import os
import uuid
import asyncio
import json
from typing import Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from celery.result import AsyncResult

app = FastAPI(
    title="Hybrid AI Lab API",
    description="Multi-agent workflow orchestration platform",
    version="0.1.0"
)

# Configure CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
    created_at: str
    updated_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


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
    task_input = run_input.dict()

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
