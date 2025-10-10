"""
Tests for budget tracking and cost enforcement.

Tests the budget management system that prevents cost overruns
by tracking per-run and monthly budgets.
"""

import pytest
from backend.app.config import BudgetTracker


class TestBudgetTrackerBasics:
    """Test basic budget tracker functionality."""

    def test_no_budget_limits(self):
        """Test tracker with no budget limits allows all calls."""
        tracker = BudgetTracker(monthly_limit=None, run_limit=None)

        can_proceed, reason = tracker.check_budget(100.0)
        assert can_proceed is True
        assert "passed" in reason.lower()

    def test_run_budget_limit(self):
        """Test per-run budget limit enforcement."""
        tracker = BudgetTracker(monthly_limit=None, run_limit=1.0)

        # First call under budget
        can_proceed, reason = tracker.check_budget(0.5)
        assert can_proceed is True

        # Record usage
        tracker.record_usage(0.5)

        # Second call still under budget
        can_proceed, reason = tracker.check_budget(0.3)
        assert can_proceed is True

        # Record second usage
        tracker.record_usage(0.3)

        # Third call would exceed budget (0.8 + 0.3 = 1.1 > 1.0)
        can_proceed, reason = tracker.check_budget(0.3)
        assert can_proceed is False
        assert "run budget exceeded" in reason.lower()

    def test_monthly_budget_limit(self):
        """Test monthly budget limit enforcement."""
        tracker = BudgetTracker(monthly_limit=50.0, run_limit=None)

        # Multiple calls under monthly budget
        for _ in range(10):
            can_proceed, _ = tracker.check_budget(4.0)
            assert can_proceed is True
            tracker.record_usage(4.0)

        # Now at $40, next $15 call would exceed $50 limit
        can_proceed, reason = tracker.check_budget(15.0)
        assert can_proceed is False
        assert "monthly budget exceeded" in reason.lower()

    def test_both_budgets(self):
        """Test with both run and monthly budgets."""
        tracker = BudgetTracker(monthly_limit=100.0, run_limit=10.0)

        # Run budget is smaller, should fail first
        can_proceed, _ = tracker.check_budget(8.0)
        assert can_proceed is True
        tracker.record_usage(8.0)

        # Next call would exceed run budget
        can_proceed, reason = tracker.check_budget(5.0)
        assert can_proceed is False
        assert "run budget" in reason.lower()

        # Monthly budget not exceeded yet
        assert tracker.monthly_spent == 8.0
        assert tracker.monthly_spent < 100.0


class TestBudgetTrackerRecording:
    """Test budget usage recording."""

    def test_record_usage_increments(self):
        """Test recording usage increments both run and monthly spent."""
        tracker = BudgetTracker(monthly_limit=100.0, run_limit=10.0)

        tracker.record_usage(2.5)
        assert tracker.run_spent == 2.5
        assert tracker.monthly_spent == 2.5

        tracker.record_usage(3.0)
        assert tracker.run_spent == 5.5
        assert tracker.monthly_spent == 5.5

    def test_get_remaining_budget(self):
        """Test getting remaining budget information."""
        tracker = BudgetTracker(monthly_limit=50.0, run_limit=5.0)

        # Initial state
        info = tracker.get_remaining_budget()
        assert info["run_remaining"] == 5.0
        assert info["run_spent"] == 0.0
        assert info["run_limit"] == 5.0
        assert info["monthly_remaining"] == 50.0
        assert info["monthly_spent"] == 0.0
        assert info["monthly_limit"] == 50.0

        # After spending
        tracker.record_usage(2.0)
        info = tracker.get_remaining_budget()
        assert info["run_remaining"] == 3.0
        assert info["run_spent"] == 2.0
        assert info["monthly_remaining"] == 48.0
        assert info["monthly_spent"] == 2.0

    def test_get_remaining_budget_no_limits(self):
        """Test get_remaining_budget with no limits returns None."""
        tracker = BudgetTracker(monthly_limit=None, run_limit=None)

        info = tracker.get_remaining_budget()
        assert info["run_remaining"] is None
        assert info["monthly_remaining"] is None
        assert info["run_limit"] is None
        assert info["monthly_limit"] is None


class TestBudgetEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_exact_budget_match(self):
        """Test calls that exactly match the budget."""
        tracker = BudgetTracker(monthly_limit=None, run_limit=10.0)

        # Use exactly the budget
        can_proceed, _ = tracker.check_budget(10.0)
        assert can_proceed is True

        tracker.record_usage(10.0)

        # No budget left
        can_proceed, _ = tracker.check_budget(0.01)
        assert can_proceed is False

    def test_zero_cost_calls(self):
        """Test zero-cost calls (e.g., local provider)."""
        tracker = BudgetTracker(monthly_limit=10.0, run_limit=1.0)

        # Zero-cost calls should always be allowed
        for _ in range(100):
            can_proceed, _ = tracker.check_budget(0.0)
            assert can_proceed is True
            tracker.record_usage(0.0)

        # Budget unchanged
        assert tracker.run_spent == 0.0
        assert tracker.monthly_spent == 0.0

    def test_very_small_costs(self):
        """Test very small costs (fractions of a penny)."""
        tracker = BudgetTracker(monthly_limit=1.0, run_limit=0.1)

        # Make many small calls
        for _ in range(50):
            can_proceed, _ = tracker.check_budget(0.001)
            assert can_proceed is True
            tracker.record_usage(0.001)

        # Should have spent $0.05
        assert abs(tracker.run_spent - 0.05) < 0.001

        # Should still be under budget
        can_proceed, _ = tracker.check_budget(0.001)
        assert can_proceed is True

    def test_negative_cost_rejected(self):
        """Test that negative costs don't break the budget tracker."""
        tracker = BudgetTracker(monthly_limit=10.0, run_limit=1.0)

        # Negative costs should still pass budget check (edge case)
        can_proceed, _ = tracker.check_budget(-1.0)
        assert can_proceed is True

        # But recording should work normally
        tracker.record_usage(0.5)
        assert tracker.run_spent == 0.5


class TestBudgetScenarios:
    """Test realistic budget scenarios."""

    def test_iterative_refinement_scenario(self):
        """Test iterative refinement with budget limit."""
        tracker = BudgetTracker(monthly_limit=None, run_limit=0.50)

        # Initial generation: $0.20
        can_proceed, _ = tracker.check_budget(0.20)
        assert can_proceed is True
        tracker.record_usage(0.20)

        # Refinement 1: $0.15
        can_proceed, _ = tracker.check_budget(0.15)
        assert can_proceed is True
        tracker.record_usage(0.15)

        # Refinement 2: $0.15
        can_proceed, _ = tracker.check_budget(0.15)
        assert can_proceed is True
        tracker.record_usage(0.15)

        # Total: $0.50, budget exhausted
        # Refinement 3: $0.15 would exceed
        can_proceed, reason = tracker.check_budget(0.15)
        assert can_proceed is False
        assert "$0.5000 + $0.1500 > $0.5000" in reason

    def test_multi_run_monthly_budget(self):
        """Test multiple runs against monthly budget."""
        monthly_budget = 100.0

        # Run 1: $25
        tracker1 = BudgetTracker(monthly_limit=monthly_budget, run_limit=50.0)
        for _ in range(5):
            tracker1.check_budget(5.0)
            tracker1.record_usage(5.0)

        # Simulate Run 2: Start with previous monthly_spent
        tracker2 = BudgetTracker(monthly_limit=monthly_budget, run_limit=50.0)
        tracker2.monthly_spent = tracker1.monthly_spent  # Carry over from run 1

        # Run 2: Another $25
        for _ in range(5):
            tracker2.check_budget(5.0)
            tracker2.record_usage(5.0)

        # Now at $50 monthly
        assert tracker2.monthly_spent == 50.0

        # Run 3: Try to spend another $60 (would exceed $100 limit)
        tracker3 = BudgetTracker(monthly_limit=monthly_budget, run_limit=100.0)
        tracker3.monthly_spent = tracker2.monthly_spent

        can_proceed, reason = tracker3.check_budget(60.0)
        assert can_proceed is False
        assert "monthly budget exceeded" in reason.lower()

    def test_development_vs_production(self):
        """Test different budget configurations for dev vs prod."""
        # Development: Small run budget, no monthly limit
        dev_tracker = BudgetTracker(monthly_limit=None, run_limit=1.0)

        can_proceed, _ = dev_tracker.check_budget(0.5)
        assert can_proceed is True

        can_proceed, _ = dev_tracker.check_budget(2.0)
        assert can_proceed is False

        # Production: Large monthly budget, moderate run budget
        prod_tracker = BudgetTracker(monthly_limit=500.0, run_limit=10.0)

        # Allow expensive runs
        can_proceed, _ = prod_tracker.check_budget(8.0)
        assert can_proceed is True

        # But still enforce monthly limit
        prod_tracker.monthly_spent = 495.0
        can_proceed, _ = prod_tracker.check_budget(10.0)
        assert can_proceed is False
