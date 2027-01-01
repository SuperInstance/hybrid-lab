"""
Database connection and session management.
"""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session as DBSession
from sqlalchemy.pool import NullPool
from contextlib import contextmanager
from app.config import settings
from app.models import Base

# Create engine
# Use NullPool for serverless/testing, switch to QueuePool for production
engine = create_engine(settings.DATABASE_URL, poolclass=NullPool, echo=False)  # Set to True for SQL debug logging

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """
    Initialize the database by creating all tables.

    Call this on application startup.
    """
    Base.metadata.create_all(bind=engine)


def get_db() -> DBSession:
    """
    Dependency function to get database session.

    Usage in FastAPI:
        @app.get("/endpoint")
        def endpoint(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def get_db_context():
    """
    Context manager for database sessions.

    Usage:
        with get_db_context() as db:
            session = crud.create_session(db, ...)
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_db_connection() -> bool:
    """
    Check if database connection is healthy.

    Returns:
        True if connection is successful, False otherwise
    """
    try:
        with engine.connect() as conn:
            # SQLAlchemy 2.0 no longer accepts a bare string as an
            # executable statement: it raises
            # "ObjectNotExecutableError: Not an executable object: 'SELECT 1'".
            conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        print(f"Database connection failed: {e}")
        return False
