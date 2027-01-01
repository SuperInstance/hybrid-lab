"""
Configuration module for Hybrid Lab.

Handles application settings, routing policies, and budget management.
"""

import os
from enum import Enum
from typing import Dict, List, Optional

from pydantic import ConfigDict, Field
from pydantic_settings import BaseSettings


class TaskType(str, Enum):
    """
    Task types for routing policy decisions.

    Categorized by computational cost and complexity.
    """

    # Cheap tasks (route to local provider)
    SEARCH = "search"
    CLASSIFICATION = "classification"
    TRANSCRIPTION = "transcription"
    EXTRACTION = "extraction"
    VALIDATION = "validation"
    SIMPLE_QA = "simple_qa"

    # Expensive tasks (route to cloud provider)
    SYNTHESIS = "synthesis"
    POLISHING = "polishing"
    LONG_FORM_GENERATION = "long_form_generation"
    PLANNING = "planning"
    CODE_GENERATION = "code_generation"
    REFINEMENT = "refinement"
    COMPLEX_REASONING = "complex_reasoning"

    # Default/unknown
    UNKNOWN = "unknown"


class RoutingPolicy:
    """
    Routing policy for model provider selection.

    Routes tasks to appropriate providers based on task type and cost.
    """

    # Cheap tasks routed to local provider
    CHEAP_TASKS = {
        TaskType.SEARCH,
        TaskType.CLASSIFICATION,
        TaskType.TRANSCRIPTION,
        TaskType.EXTRACTION,
        TaskType.VALIDATION,
        TaskType.SIMPLE_QA,
    }

    # Expensive tasks routed to cloud provider
    EXPENSIVE_TASKS = {
        TaskType.SYNTHESIS,
        TaskType.POLISHING,
        TaskType.LONG_FORM_GENERATION,
        TaskType.PLANNING,
        TaskType.CODE_GENERATION,
        TaskType.REFINEMENT,
        TaskType.COMPLEX_REASONING,
    }

    @classmethod
    def get_provider_for_task(cls, task_type: TaskType, default_provider: str = "local") -> str:
        """
        Determine provider for given task type.

        Args:
            task_type: Type of task to route
            default_provider: Default provider if no cloud provider configured

        Returns:
            Provider name (local, openai, anthropic)
        """
        # Cheap tasks always go to local
        if task_type in cls.CHEAP_TASKS:
            return "local"

        # Expensive tasks go to cloud if available
        if task_type in cls.EXPENSIVE_TASKS:
            # Check if cloud provider is configured
            if os.getenv("ANTHROPIC_API_KEY"):
                return "anthropic"
            elif os.getenv("OPENAI_API_KEY"):
                return "openai"
            else:
                # Fall back to local if no cloud provider configured
                return "local"

        # Unknown tasks use default
        return default_provider

    @classmethod
    def infer_task_type(cls, context: Optional[Dict] = None, model_hint: Optional[str] = None) -> TaskType:
        """
        Infer task type from context.

        Args:
            context: Context dictionary with task information
            model_hint: Optional model hint

        Returns:
            Inferred task type
        """
        if not context:
            return TaskType.UNKNOWN

        # Check explicit task_type
        task_type_str = context.get("task_type", "").lower()

        # Map common task types
        task_type_map = {
            "search": TaskType.SEARCH,
            "classification": TaskType.CLASSIFICATION,
            "transcription": TaskType.TRANSCRIPTION,
            "extraction": TaskType.EXTRACTION,
            "validation": TaskType.VALIDATION,
            "simple_qa": TaskType.SIMPLE_QA,
            "synthesis": TaskType.SYNTHESIS,
            "polishing": TaskType.POLISHING,
            "long_form_generation": TaskType.LONG_FORM_GENERATION,
            "planning": TaskType.PLANNING,
            "code_generation": TaskType.CODE_GENERATION,
            "refinement": TaskType.REFINEMENT,
            "complex_reasoning": TaskType.COMPLEX_REASONING,
        }

        if task_type_str in task_type_map:
            return task_type_map[task_type_str]

        # Infer from context
        if "search" in task_type_str or context.get("query"):
            return TaskType.SEARCH
        elif "classify" in task_type_str or "label" in task_type_str:
            return TaskType.CLASSIFICATION
        elif "transcribe" in task_type_str or "audio" in task_type_str:
            return TaskType.TRANSCRIPTION
        elif "extract" in task_type_str:
            return TaskType.EXTRACTION
        elif "plan" in task_type_str:
            return TaskType.PLANNING
        elif "code" in task_type_str or "patch" in task_type_str:
            return TaskType.CODE_GENERATION
        elif "refine" in task_type_str or "improve" in task_type_str:
            return TaskType.REFINEMENT
        elif "polish" in task_type_str or "edit" in task_type_str:
            return TaskType.POLISHING
        elif "generate" in task_type_str or "write" in task_type_str or "story" in task_type_str:
            return TaskType.LONG_FORM_GENERATION

        return TaskType.UNKNOWN


class BudgetTracker:
    """
    Track model usage costs against budget limits.

    Supports per-run and global monthly budgets.
    """

    def __init__(self, monthly_limit: Optional[float] = None, run_limit: Optional[float] = None):
        """
        Initialize budget tracker.

        Args:
            monthly_limit: Monthly budget limit in USD
            run_limit: Per-run budget limit in USD
        """
        self.monthly_limit = monthly_limit
        self.run_limit = run_limit
        self.run_spent = 0.0
        # In production, monthly_spent would be persisted to database
        self.monthly_spent = 0.0

    def check_budget(self, estimated_cost: float = 0.0) -> tuple[bool, str]:
        """
        Check if budget allows this call.

        Args:
            estimated_cost: Estimated cost of the call

        Returns:
            Tuple of (allowed: bool, reason: str)
        """
        # Check run budget
        if self.run_limit is not None:
            if self.run_spent + estimated_cost > self.run_limit:
                return (
                    False,
                    f"Run budget exceeded (${self.run_spent:.4f} + ${estimated_cost:.4f} > ${self.run_limit:.4f})",
                )

        # Check monthly budget
        if self.monthly_limit is not None:
            if self.monthly_spent + estimated_cost > self.monthly_limit:
                return (
                    False,
                    f"Monthly budget exceeded (${self.monthly_spent:.4f} + ${estimated_cost:.4f} > ${self.monthly_limit:.4f})",
                )

        return True, "Budget check passed"

    def record_usage(self, cost: float):
        """
        Record actual cost.

        Args:
            cost: Actual cost in USD
        """
        self.run_spent += cost
        self.monthly_spent += cost

    def get_remaining_budget(self) -> Dict[str, Optional[float]]:
        """
        Get remaining budget information.

        Returns:
            Dict with run and monthly remaining budgets
        """
        return {
            "run_remaining": self.run_limit - self.run_spent if self.run_limit else None,
            "run_spent": self.run_spent,
            "run_limit": self.run_limit,
            "monthly_remaining": self.monthly_limit - self.monthly_spent if self.monthly_limit else None,
            "monthly_spent": self.monthly_spent,
            "monthly_limit": self.monthly_limit,
        }


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    model_config = ConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    # API Settings
    API_HOST: str = Field(default="0.0.0.0", description="API host")
    API_PORT: int = Field(default=8000, description="API port")
    API_RELOAD: bool = Field(default=False, description="Enable hot reload")

    # CORS Settings
    CORS_ORIGINS: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:8000"],
        description="Allowed CORS origins",
    )

    # Model Provider Settings
    MODEL_PROVIDER: str = Field(default="local", description="Default model provider (local, openai, anthropic)")

    OPENAI_API_KEY: Optional[str] = Field(default=None, description="OpenAI API key")
    ANTHROPIC_API_KEY: Optional[str] = Field(default=None, description="Anthropic API key")

    # Budget Settings
    MODEL_BUDGET: Optional[float] = Field(
        default=None,
        description="Per-run model budget limit in USD (e.g., 1.0 for $1.00)",
    )

    MODEL_BUDGET_MONTHLY: Optional[float] = Field(
        default=None,
        description="Monthly model budget limit in USD",
    )

    # Routing Policy Settings
    ROUTING_ENABLED: bool = Field(
        default=True,
        description="Enable intelligent routing based on task type",
    )

    FORCE_LOCAL: bool = Field(
        default=False,
        description="Force all tasks to local provider (for testing)",
    )

    # Redis Settings (for workers)
    REDIS_HOST: str = Field(default="localhost", description="Redis host")
    REDIS_PORT: int = Field(default=6379, description="Redis port")
    REDIS_DB: int = Field(default=0, description="Redis database number")

    # Celery Settings
    CELERY_BROKER_URL: str = Field(
        default="redis://localhost:6379/0",
        description="Celery broker URL",
    )
    CELERY_RESULT_BACKEND: str = Field(
        default="redis://localhost:6379/0",
        description="Celery result backend",
    )

    # Database Settings (for orchestrator)
    DATABASE_URL: Optional[str] = Field(
        default=None,
        description="PostgreSQL database URL",
    )


# Global settings instance
settings = Settings()


def get_budget_tracker() -> BudgetTracker:
    """
    Get budget tracker instance.

    Returns:
        BudgetTracker configured from settings
    """
    return BudgetTracker(monthly_limit=settings.MODEL_BUDGET_MONTHLY, run_limit=settings.MODEL_BUDGET)


def get_routing_policy() -> RoutingPolicy:
    """
    Get routing policy instance.

    Returns:
        RoutingPolicy instance
    """
    return RoutingPolicy()
