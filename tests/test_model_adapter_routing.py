"""
Tests for ModelAdapter routing policy integration.

Tests the ModelAdapter's integration with routing policy, budget tracking,
and sensitive data redaction.
"""

import os
import pytest
from backend.app.model_adapter import ModelAdapter
from backend.app.config import BudgetTracker, TaskType


class TestModelAdapterRedaction:
    """Test sensitive data redaction."""

    def test_redact_api_keys(self):
        """Test API key redaction."""
        adapter = ModelAdapter(provider="local")

        # OpenAI-style key
        text = "My key is sk-abc123def456ghi789jkl012mno345pqr"
        redacted = adapter.redact(text)
        assert "sk-abc123" not in redacted
        assert "[REDACTED_API_KEY]" in redacted

        # Generic API key
        text = 'api_key = "abc123def456ghi789"'
        redacted = adapter.redact(text)
        assert "abc123" not in redacted
        assert "[REDACTED_API_KEY]" in redacted

    def test_redact_passwords(self):
        """Test password redaction."""
        adapter = ModelAdapter(provider="local")

        text = 'password = "super_secret_123"'
        redacted = adapter.redact(text)
        assert "super_secret_123" not in redacted
        assert "password=[REDACTED]" in redacted

    def test_redact_emails(self):
        """Test email redaction."""
        adapter = ModelAdapter(provider="local")

        text = "Contact me at user@example.com for details"
        redacted = adapter.redact(text)
        assert "user@example.com" not in redacted
        assert "[REDACTED_EMAIL]" in redacted

    def test_redact_ssn(self):
        """Test SSN redaction."""
        adapter = ModelAdapter(provider="local")

        text = "SSN: 123-45-6789"
        redacted = adapter.redact(text)
        assert "123-45-6789" not in redacted
        assert "[REDACTED_SSN]" in redacted

    def test_redact_credit_cards(self):
        """Test credit card redaction."""
        adapter = ModelAdapter(provider="local")

        text = "Card: 4532-1234-5678-9010"
        redacted = adapter.redact(text)
        assert "4532-1234-5678-9010" not in redacted
        assert "[REDACTED_CC]" in redacted

    def test_redact_phone_numbers(self):
        """Test phone number redaction."""
        adapter = ModelAdapter(provider="local")

        text = "Call 555-123-4567"
        redacted = adapter.redact(text)
        assert "555-123-4567" not in redacted
        assert "[REDACTED_PHONE]" in redacted

    def test_redact_url_tokens(self):
        """Test URL token/secret redaction."""
        adapter = ModelAdapter(provider="local")

        text = "https://api.example.com/endpoint?token=abc123secret"
        redacted = adapter.redact(text)
        assert "abc123secret" not in redacted
        assert "[REDACTED_PARAMS]" in redacted

    def test_redact_multiple_patterns(self):
        """Test redacting multiple patterns in one text."""
        adapter = ModelAdapter(provider="local")

        text = """
        API Key: sk-abc123def456ghi789jkl012mno345pqr
        Password: secret123
        Email: admin@company.com
        Phone: 555-123-4567
        """
        redacted = adapter.redact(text)

        assert "sk-abc123" not in redacted
        assert "secret123" not in redacted
        assert "admin@company.com" not in redacted
        assert "555-123-4567" not in redacted

        assert "[REDACTED_API_KEY]" in redacted
        assert "[REDACTED]" in redacted
        assert "[REDACTED_EMAIL]" in redacted
        assert "[REDACTED_PHONE]" in redacted


class TestModelAdapterCostEstimation:
    """Test cost estimation."""

    def test_estimate_cost_local(self):
        """Test local provider has zero cost."""
        adapter = ModelAdapter(provider="local")

        from backend.app.model_adapter import ModelProvider

        cost = adapter._estimate_cost("Test prompt", ModelProvider.LOCAL)
        assert cost == 0.0

    def test_estimate_cost_openai(self):
        """Test OpenAI cost estimation."""
        adapter = ModelAdapter(provider="local")

        from backend.app.model_adapter import ModelProvider

        # 100 chars = ~25 tokens, at $0.0015/1k = $0.0000375
        prompt = "x" * 100
        cost = adapter._estimate_cost(prompt, ModelProvider.OPENAI)
        assert cost > 0.0
        assert cost < 0.001  # Should be very small

    def test_estimate_cost_anthropic(self):
        """Test Anthropic cost estimation."""
        adapter = ModelAdapter(provider="local")

        from backend.app.model_adapter import ModelProvider

        prompt = "x" * 1000  # ~250 tokens
        cost = adapter._estimate_cost(prompt, ModelProvider.ANTHROPIC)
        assert cost > 0.0
        assert cost > adapter._estimate_cost(prompt, ModelProvider.OPENAI)  # Anthropic is more expensive

    def test_estimate_cost_scales_with_length(self):
        """Test cost scales with prompt length."""
        adapter = ModelAdapter(provider="local")

        from backend.app.model_adapter import ModelProvider

        short_prompt = "x" * 100
        long_prompt = "x" * 1000

        short_cost = adapter._estimate_cost(short_prompt, ModelProvider.OPENAI)
        long_cost = adapter._estimate_cost(long_prompt, ModelProvider.OPENAI)

        assert long_cost > short_cost
        assert abs(long_cost / short_cost - 10.0) < 1.0  # ~10x longer = ~10x cost


class TestModelAdapterRouting:
    """Test routing policy integration."""

    def test_routing_disabled_uses_env_provider(self, monkeypatch):
        """Test routing disabled falls back to MODEL_PROVIDER env var."""
        monkeypatch.setenv("MODEL_PROVIDER", "openai")
        monkeypatch.setenv("ROUTING_ENABLED", "false")

        # Reload settings to pick up environment changes
        import importlib
        from backend.app import config
        importlib.reload(config)

        adapter = ModelAdapter()
        result = adapter.send("Test prompt", context={"task_type": "synthesis"})

        # Should use openai (from env) not anthropic (from routing)
        assert result["provider"] == "openai"

    def test_routing_enabled_cheap_task(self, monkeypatch):
        """Test cheap task routes to local even with cloud keys."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
        monkeypatch.setenv("ROUTING_ENABLED", "true")

        adapter = ModelAdapter()
        result = adapter.send("Find documents", context={"task_type": "search"})

        # Should route to local despite having cloud key
        assert result["provider"] == "local"
        assert result["cost"] == 0.0

    def test_routing_enabled_expensive_task(self, monkeypatch):
        """Test expensive task routes to cloud when key available."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
        monkeypatch.setenv("ROUTING_ENABLED", "true")
        monkeypatch.delenv("MODEL_PROVIDER", raising=False)
        monkeypatch.delenv("FORCE_LOCAL", raising=False)

        # Reload settings to pick up environment changes
        import importlib
        from backend.app import config
        importlib.reload(config)

        adapter = ModelAdapter()
        result = adapter.send("Write a detailed article", context={"task_type": "synthesis"})

        # Should route to anthropic for synthesis
        assert result["provider"] == "anthropic"
        assert result["cost"] > 0.0

    def test_force_local_overrides_routing(self, monkeypatch):
        """Test FORCE_LOCAL overrides routing policy."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
        monkeypatch.setenv("ROUTING_ENABLED", "true")
        monkeypatch.setenv("FORCE_LOCAL", "true")

        # Reload settings to pick up environment changes
        import importlib
        from backend.app import config
        importlib.reload(config)

        adapter = ModelAdapter()
        result = adapter.send("Complex synthesis", context={"task_type": "synthesis"})

        # Should use local despite expensive task and cloud key
        assert result["provider"] == "local"
        assert result["cost"] == 0.0

    def test_explicit_provider_overrides_routing(self, monkeypatch):
        """Test explicit provider parameter overrides routing."""
        monkeypatch.setenv("ROUTING_ENABLED", "true")
        monkeypatch.delenv("FORCE_LOCAL", raising=False)

        # Reload settings to pick up environment changes
        import importlib
        from backend.app import config
        importlib.reload(config)

        # Explicitly request openai
        adapter = ModelAdapter(provider="openai")
        result = adapter.send("Search query", context={"task_type": "search"})

        # Should use openai despite search being cheap (normally local)
        assert result["provider"] == "openai"


class TestModelAdapterBudgetEnforcement:
    """Test budget enforcement integration."""

    def test_budget_exceeded_run_limit(self):
        """Test run budget limit blocks expensive calls."""
        # Create tracker with small run budget
        tracker = BudgetTracker(monthly_limit=None, run_limit=0.01)
        adapter = ModelAdapter(provider="anthropic", budget_tracker=tracker)

        # Make a call that would exceed budget
        result = adapter.send("x" * 10000, context={"task_type": "synthesis"})

        # Should be blocked by budget
        assert "error" in result
        assert "budget exceeded" in result["error"].lower()
        assert result["cost"] == 0.0  # No cost incurred

    def test_budget_allows_cheap_tasks(self):
        """Test budget doesn't block cheap (free) tasks."""
        # Create tracker with zero budget
        tracker = BudgetTracker(monthly_limit=None, run_limit=0.0)
        adapter = ModelAdapter(provider="local", budget_tracker=tracker)

        # Make many local calls (free)
        for _ in range(10):
            result = adapter.send("Test", context={"task_type": "search"})
            assert "error" not in result
            assert result["provider"] == "local"

    def test_budget_tracks_usage(self):
        """Test budget tracker records actual usage."""
        tracker = BudgetTracker(monthly_limit=1.0, run_limit=1.0)
        adapter = ModelAdapter(provider="openai", budget_tracker=tracker)

        # Make a call
        result = adapter.send("Test prompt", context={"task_type": "synthesis"})

        # Usage should be recorded
        assert tracker.run_spent > 0.0
        assert tracker.monthly_spent > 0.0
        assert tracker.run_spent == result["cost"]

    def test_budget_iterative_calls(self):
        """Test budget across multiple calls."""
        tracker = BudgetTracker(monthly_limit=None, run_limit=0.01)
        adapter = ModelAdapter(provider="local", budget_tracker=tracker)

        # Make several small local calls (free)
        for i in range(5):
            result = adapter.send(f"Test {i}", context={"task_type": "search"})
            assert "error" not in result

        # Budget should still be fine (all free)
        assert tracker.run_spent == 0.0

        # Now try an expensive call
        adapter_expensive = ModelAdapter(provider="anthropic", budget_tracker=tracker)
        result = adapter_expensive.send("x" * 10000, context={"task_type": "synthesis"})

        # Should exceed budget
        assert "error" in result


class TestModelAdapterPromptValidation:
    """Test prompt size validation."""

    def test_large_prompt_rejected(self):
        """Test very large prompts are rejected."""
        adapter = ModelAdapter(provider="local")

        # Create 200 KB prompt (exceeds 100 KB limit)
        large_prompt = "x" * (200 * 1024)
        result = adapter.send(large_prompt, context={"task_type": "search"})

        assert "error" in result
        assert "too large" in result["error"].lower()
        assert result["cost"] == 0.0

    def test_normal_prompt_accepted(self):
        """Test normal-sized prompts are accepted."""
        adapter = ModelAdapter(provider="local")

        # Create 10 KB prompt (well under limit)
        prompt = "x" * (10 * 1024)
        result = adapter.send(prompt, context={"task_type": "search"})

        assert "error" not in result
        assert "text" in result


class TestModelAdapterEndToEnd:
    """Test complete end-to-end scenarios."""

    def test_orchestrator_workflow(self, monkeypatch):
        """Test complete orchestrator workflow with routing and budget."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
        monkeypatch.setenv("ROUTING_ENABLED", "true")

        # Shared budget tracker for the run
        tracker = BudgetTracker(monthly_limit=None, run_limit=1.0)

        # Step 1: Planner (expensive → anthropic)
        adapter1 = ModelAdapter(budget_tracker=tracker)
        plan = adapter1.send("Create plan", context={"task_type": "planning"})
        assert plan["provider"] == "anthropic"
        assert plan["cost"] > 0.0

        # Step 2: Executor (expensive → anthropic)
        adapter2 = ModelAdapter(budget_tracker=tracker)
        code = adapter2.send("Generate code", context={"task_type": "code_generation"})
        assert code["provider"] == "anthropic"
        assert code["cost"] > 0.0

        # Step 3: Validator (cheap → local, free)
        adapter3 = ModelAdapter(budget_tracker=tracker)
        validation = adapter3.send("Validate code", context={"task_type": "validation"})
        assert validation["provider"] == "local"
        assert validation["cost"] == 0.0

        # Budget should be under limit
        assert tracker.run_spent < 1.0

    def test_hybrid_cost_savings(self, monkeypatch):
        """Test cost savings from hybrid routing."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
        monkeypatch.setenv("ROUTING_ENABLED", "true")

        tracker_hybrid = BudgetTracker(monthly_limit=None, run_limit=10.0)
        tracker_all_cloud = BudgetTracker(monthly_limit=None, run_limit=10.0)

        # Hybrid: routing enabled
        adapter_hybrid = ModelAdapter(budget_tracker=tracker_hybrid)

        # All cloud: explicit anthropic
        adapter_cloud = ModelAdapter(provider="anthropic", budget_tracker=tracker_all_cloud)

        # Same workflow
        tasks = [
            ("Search", {"task_type": "search"}),  # Cheap
            ("Plan", {"task_type": "planning"}),  # Expensive
            ("Validate", {"task_type": "validation"}),  # Cheap
            ("Synthesize", {"task_type": "synthesis"}),  # Expensive
        ]

        for prompt, context in tasks:
            adapter_hybrid.send(prompt, context=context)
            adapter_cloud.send(prompt, context=context)

        # Hybrid should cost less (2 tasks are free)
        assert tracker_hybrid.run_spent < tracker_all_cloud.run_spent
        assert tracker_hybrid.run_spent > 0.0  # But not zero (2 expensive tasks)
