"""
CRUD operations for sessions.
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import desc
import uuid

from app.models import Session, SessionStatus


def create_session(
    db: DBSession,
    title: str,
    description: Optional[str] = None,
    model_hint: Optional[str] = "local",
    allowed_files: Optional[List[str]] = None,
    max_patch_size: Optional[float] = 100.0,
    created_by: str = "user"
) -> Session:
    """
    Create a new session.

    Args:
        db: Database session
        title: Session title
        description: Session description
        model_hint: Model to use
        allowed_files: List of allowed file paths
        max_patch_size: Max patch size in KB
        created_by: User who created the session

    Returns:
        Created session object
    """
    session = Session(
        id=uuid.uuid4(),
        title=title,
        description=description,
        model_hint=model_hint,
        allowed_files=allowed_files,
        max_patch_size=max_patch_size,
        status=SessionStatus.CREATED,
        created_by=created_by,
        created_at=datetime.utcnow()
    )

    db.add(session)
    db.commit()
    db.refresh(session)

    return session


def get_session(db: DBSession, session_id: str) -> Optional[Session]:
    """
    Get a session by ID.

    Args:
        db: Database session
        session_id: Session UUID

    Returns:
        Session object or None if not found
    """
    try:
        session_uuid = uuid.UUID(session_id)
        return db.query(Session).filter(Session.id == session_uuid).first()
    except (ValueError, AttributeError):
        return None


def update_session_status(
    db: DBSession,
    session_id: str,
    status: SessionStatus,
    output_json: Optional[dict] = None,
    actual_cost: Optional[float] = None
) -> Optional[Session]:
    """
    Update session status and optionally set output/cost.

    Args:
        db: Database session
        session_id: Session UUID
        status: New status
        output_json: Model output (optional)
        actual_cost: Actual cost (optional)

    Returns:
        Updated session or None if not found
    """
    session = get_session(db, session_id)

    if not session:
        return None

    session.status = status
    session.updated_at = datetime.utcnow()

    if output_json is not None:
        session.output_json = output_json

    if actual_cost is not None:
        session.actual_cost = actual_cost

    if status == SessionStatus.PROCESSING and not session.started_at:
        session.started_at = datetime.utcnow()

    if status in [SessionStatus.COMPLETED, SessionStatus.FAILED]:
        session.completed_at = datetime.utcnow()

    db.commit()
    db.refresh(session)

    return session


def approve_session(
    db: DBSession,
    session_id: str,
    approved_by: str = "user"
) -> Optional[Session]:
    """
    Approve a session for execution.

    Args:
        db: Database session
        session_id: Session UUID
        approved_by: User who approved

    Returns:
        Approved session or None if not found
    """
    session = get_session(db, session_id)

    if not session:
        return None

    session.approved = True
    session.approved_by = approved_by
    session.approved_at = datetime.utcnow()
    session.status = SessionStatus.APPROVED
    session.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(session)

    return session


def list_sessions(
    db: DBSession,
    limit: int = 100,
    offset: int = 0,
    status: Optional[SessionStatus] = None
) -> List[Session]:
    """
    List sessions with optional filtering.

    Args:
        db: Database session
        limit: Maximum number of results
        offset: Offset for pagination
        status: Filter by status (optional)

    Returns:
        List of session objects
    """
    query = db.query(Session).order_by(desc(Session.created_at))

    if status:
        query = query.filter(Session.status == status)

    return query.limit(limit).offset(offset).all()


def delete_session(db: DBSession, session_id: str) -> bool:
    """
    Delete a session.

    Args:
        db: Database session
        session_id: Session UUID

    Returns:
        True if deleted, False if not found
    """
    session = get_session(db, session_id)

    if not session:
        return False

    db.delete(session)
    db.commit()

    return True
