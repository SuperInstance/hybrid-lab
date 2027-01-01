"""
SQLAlchemy database models for orchestrator sessions and events.
"""

import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, String, DateTime, Boolean, Text, Float, JSON, Enum as SQLEnum, Uuid
from sqlalchemy.ext.declarative import declarative_base
import enum

Base = declarative_base()


class SessionStatus(str, enum.Enum):
    """Session status enumeration."""

    CREATED = "created"
    PENDING = "pending"
    PROCESSING = "processing"
    APPROVED = "approved"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Session(Base):
    """
    Session model representing a user action/task.

    A session tracks the lifecycle of an orchestrated task from creation
    to completion, including prompts, model outputs, costs, and provenance.
    """

    __tablename__ = "sessions"

    id = Column(Uuid(), primary_key=True, default=uuid.uuid4)
    status = Column(SQLEnum(SessionStatus), default=SessionStatus.CREATED, nullable=False)

    # Task metadata
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    model_hint = Column(String(100), nullable=True)  # e.g., "claude", "gpt-4", "local"

    # Permissions and constraints
    allowed_files = Column(JSON, nullable=True)  # List of allowed file paths
    max_patch_size = Column(Float, nullable=True)  # Max patch size in KB

    # Prompts and outputs
    prompt = Column(Text, nullable=True)  # Rendered prompt sent to model
    output_json = Column(JSON, nullable=True)  # Model response (plan, patches, etc.)

    # Cost tracking
    cost_estimate = Column(Float, default=0.0)  # Estimated cost in USD
    actual_cost = Column(Float, nullable=True)  # Actual cost after execution

    # Provenance and audit
    provenance_json = Column(JSON, nullable=True)  # Full audit trail
    created_by = Column(String(255), nullable=True)  # User ID or "system"

    # Approval workflow
    approved = Column(Boolean, default=False)
    approved_by = Column(String(255), nullable=True)
    approved_at = Column(DateTime, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<Session(id={self.id}, title={self.title}, status={self.status})>"

    def to_dict(self):
        """Convert session to dictionary."""
        return {
            "id": str(self.id),
            "status": self.status.value if isinstance(self.status, SessionStatus) else self.status,
            "title": self.title,
            "description": self.description,
            "model_hint": self.model_hint,
            "allowed_files": self.allowed_files,
            "max_patch_size": self.max_patch_size,
            "prompt": self.prompt,
            "output_json": self.output_json,
            "cost_estimate": self.cost_estimate,
            "actual_cost": self.actual_cost,
            "provenance_json": self.provenance_json,
            "created_by": self.created_by,
            "approved": self.approved,
            "approved_by": self.approved_by,
            "approved_at": self.approved_at.isoformat() if self.approved_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


# Pydantic request/response models
# import must follow the model classes above
from pydantic import BaseModel, Field  # noqa: E402


class ActionRequest(BaseModel):
    """Request model for POST /action."""

    title: str = Field(..., min_length=1, max_length=500, description="Task title")
    description: Optional[str] = Field(None, description="Detailed task description")
    model_hint: Optional[str] = Field("local", description="Model to use (claude, gpt-4, local)")
    allowed_files: Optional[list[str]] = Field(None, description="List of allowed file paths")
    max_patch_size: Optional[float] = Field(100.0, description="Max patch size in KB")


class ActionResponse(BaseModel):
    """Response model for POST /action."""

    session_id: str = Field(..., description="Created session UUID")
    status: str = Field(..., description="Session status")
    message: str = Field(..., description="Success message")


class SessionResponse(BaseModel):
    """Response model for GET /session/{id}."""

    id: str
    status: str
    title: str
    description: Optional[str] = None
    model_hint: Optional[str] = None
    allowed_files: Optional[list[str]] = None
    prompt: Optional[str] = None
    output_json: Optional[dict] = None
    cost_estimate: float = 0.0
    actual_cost: Optional[float] = None
    approved: bool = False
    created_at: str
    updated_at: str


class ApproveRequest(BaseModel):
    """Request model for POST /session/{id}/approve."""

    approved_by: Optional[str] = Field("user", description="User who approved")


class ApproveResponse(BaseModel):
    """Response model for POST /session/{id}/approve."""

    session_id: str
    status: str
    message: str
