"""
Custom exceptions for Hybrid Lab API.

Provides specific exception types for better error handling and debugging.
"""

from typing import Optional, Any, Dict


class HybridLabError(Exception):
    """Base exception for Hybrid Lab errors."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


class RunNotFoundError(HybridLabError):
    """Raised when a run cannot be found."""

    def __init__(self, run_id: str):
        super().__init__(
            message=f"Run {run_id} not found",
            details={"run_id": run_id}
        )


class RunNotCompletedError(HybridLabError):
    """Raised when operation requires completed run."""

    def __init__(self, run_id: str, current_status: str):
        super().__init__(
            message=f"Run {run_id} is not completed. Current status: {current_status}",
            details={"run_id": run_id, "status": current_status}
        )


class CeleryUnavailableError(HybridLabError):
    """Raised when Celery workers are not available."""

    def __init__(self):
        super().__init__(
            message="Celery is not available. Please ensure Redis and Celery workers are running."
        )


class BudgetExceededError(HybridLabError):
    """Raised when budget limit is exceeded."""

    def __init__(self, message: str, spent: float, limit: float):
        super().__init__(
            message=message,
            details={"spent": spent, "limit": limit}
        )


class ValidationError(HybridLabError):
    """Raised when input validation fails."""

    def __init__(self, message: str, field: Optional[str] = None):
        super().__init__(
            message=message,
            details={"field": field} if field else {}
        )


class ExternalServiceError(HybridLabError):
    """Raised when external service call fails."""

    def __init__(self, service: str, message: str):
        super().__init__(
            message=f"{service} error: {message}",
            details={"service": service}
        )


class LLMProviderError(ExternalServiceError):
    """Raised when LLM provider fails."""

    def __init__(self, provider: str, message: str):
        super().__init__(service=f"LLM Provider ({provider})", message=message)


class RedisConnectionError(ExternalServiceError):
    """Raised when Redis connection fails."""

    def __init__(self, message: str):
        super().__init__(service="Redis", message=message)
