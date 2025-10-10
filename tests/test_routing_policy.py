"""
Tests for routing policy and task type inference.

Tests the intelligent routing system that directs tasks to appropriate providers
based on task complexity (cheap → local, expensive → cloud).
"""

import os
import pytest
from backend.app.config import RoutingPolicy, TaskType


class TestTaskTypeInference:
    """Test task type inference from context."""

    def test_explicit_task_type(self):
        """Test explicit task_type in context."""
        policy = RoutingPolicy()

        # Cheap tasks
        assert policy.infer_task_type({"task_type": "search"}) == TaskType.SEARCH
        assert policy.infer_task_type({"task_type": "classification"}) == TaskType.CLASSIFICATION
        assert policy.infer_task_type({"task_type": "transcription"}) == TaskType.TRANSCRIPTION

        # Expensive tasks
        assert policy.infer_task_type({"task_type": "synthesis"}) == TaskType.SYNTHESIS
        assert policy.infer_task_type({"task_type": "planning"}) == TaskType.PLANNING
        assert policy.infer_task_type({"task_type": "code_generation"}) == TaskType.CODE_GENERATION

    def test_inferred_from_context(self):
        """Test task type inferred from context keys."""
        policy = RoutingPolicy()

        # Search inferred from query
        assert policy.infer_task_type({"query": "find documents"}) == TaskType.SEARCH

        # Planning inferred from plan keyword
        context = {"task_type": "create plan for feature"}
        assert policy.infer_task_type(context) == TaskType.PLANNING

        # Code generation inferred from code keyword
        context = {"task_type": "generate code for API"}
        assert policy.infer_task_type(context) == TaskType.CODE_GENERATION

    def test_unknown_task_type(self):
        """Test unknown task type returns UNKNOWN."""
        policy = RoutingPolicy()

        assert policy.infer_task_type({}) == TaskType.UNKNOWN
        assert policy.infer_task_type(None) == TaskType.UNKNOWN
        assert policy.infer_task_type({"random": "value"}) == TaskType.UNKNOWN


class TestProviderSelection:
    """Test provider selection based on task type."""

    def test_cheap_tasks_route_to_local(self):
        """Test cheap tasks always route to local provider."""
        policy = RoutingPolicy()

        # All cheap tasks should route to local
        assert policy.get_provider_for_task(TaskType.SEARCH) == "local"
        assert policy.get_provider_for_task(TaskType.CLASSIFICATION) == "local"
        assert policy.get_provider_for_task(TaskType.TRANSCRIPTION) == "local"
        assert policy.get_provider_for_task(TaskType.EXTRACTION) == "local"
        assert policy.get_provider_for_task(TaskType.VALIDATION) == "local"
        assert policy.get_provider_for_task(TaskType.SIMPLE_QA) == "local"

    def test_expensive_tasks_with_anthropic_key(self, monkeypatch):
        """Test expensive tasks route to Anthropic when key is set."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        policy = RoutingPolicy()

        assert policy.get_provider_for_task(TaskType.SYNTHESIS) == "anthropic"
        assert policy.get_provider_for_task(TaskType.PLANNING) == "anthropic"
        assert policy.get_provider_for_task(TaskType.CODE_GENERATION) == "anthropic"

    def test_expensive_tasks_with_openai_key(self, monkeypatch):
        """Test expensive tasks route to OpenAI when only OpenAI key is set."""
        # Clear any existing API keys
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")
        policy = RoutingPolicy()

        assert policy.get_provider_for_task(TaskType.SYNTHESIS) == "openai"
        assert policy.get_provider_for_task(TaskType.PLANNING) == "openai"

    def test_expensive_tasks_no_keys(self, monkeypatch):
        """Test expensive tasks fall back to local when no cloud keys available."""
        # Clear any existing API keys
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        policy = RoutingPolicy()

        assert policy.get_provider_for_task(TaskType.SYNTHESIS) == "local"
        assert policy.get_provider_for_task(TaskType.PLANNING) == "local"

    def test_anthropic_preferred_over_openai(self, monkeypatch):
        """Test Anthropic is preferred when both keys are set."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")
        policy = RoutingPolicy()

        # Anthropic should be preferred for expensive tasks
        assert policy.get_provider_for_task(TaskType.SYNTHESIS) == "anthropic"

    def test_unknown_task_uses_default(self):
        """Test unknown tasks use the default provider."""
        policy = RoutingPolicy()

        assert policy.get_provider_for_task(TaskType.UNKNOWN, default_provider="local") == "local"
        assert policy.get_provider_for_task(TaskType.UNKNOWN, default_provider="openai") == "openai"


class TestRoutingPolicyIntegration:
    """Test end-to-end routing policy scenarios."""

    def test_hybrid_workflow(self, monkeypatch):
        """Test a hybrid workflow with cheap and expensive tasks."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        policy = RoutingPolicy()

        # Workflow: search (cheap) → planning (expensive) → validation (cheap)

        # Step 1: Search for documents (cheap)
        task1 = policy.infer_task_type({"task_type": "search", "query": "find docs"})
        provider1 = policy.get_provider_for_task(task1)
        assert task1 == TaskType.SEARCH
        assert provider1 == "local"  # Cheap → local

        # Step 2: Plan implementation (expensive)
        task2 = policy.infer_task_type({"task_type": "planning", "goal": "implement auth"})
        provider2 = policy.get_provider_for_task(task2)
        assert task2 == TaskType.PLANNING
        assert provider2 == "anthropic"  # Expensive → cloud

        # Step 3: Validate code (cheap)
        task3 = policy.infer_task_type({"task_type": "validation", "code": "..."})
        provider3 = policy.get_provider_for_task(task3)
        assert task3 == TaskType.VALIDATION
        assert provider3 == "local"  # Cheap → local

    def test_case_insensitive_task_types(self):
        """Test task type matching is case-insensitive."""
        policy = RoutingPolicy()

        assert policy.infer_task_type({"task_type": "SEARCH"}) == TaskType.SEARCH
        assert policy.infer_task_type({"task_type": "Search"}) == TaskType.SEARCH
        assert policy.infer_task_type({"task_type": "SYNTHESIS"}) == TaskType.SYNTHESIS
