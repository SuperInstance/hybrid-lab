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
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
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

    # TODO: Enqueue session for executor worker
    # For now, just log
    print(f"Session {session_id} approved and ready for execution")

    return ApproveResponse(
        session_id=session_id,
        status=session.status.value,
        message="Session approved successfully"
    )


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
