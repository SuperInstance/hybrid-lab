"""
Tests for circuit breaker implementation.
"""

import pytest
import time
from backend.app.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerError,
    CircuitState,
    circuit_breaker
)


class TestCircuitBreakerBasics:
    """Test basic circuit breaker functionality."""

    def test_initial_state_closed(self):
        """Test that circuit starts in CLOSED state."""
        cb = CircuitBreaker(failure_threshold=3, timeout=1.0)
        assert cb.state == CircuitState.CLOSED
        assert cb.is_closed
        assert not cb.is_open

    def test_successful_call(self):
        """Test successful function call."""
        cb = CircuitBreaker()

        def success_func():
            return "success"

        result = cb.call(success_func)
        assert result == "success"
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0

    def test_single_failure_stays_closed(self):
        """Test that single failure doesn't open circuit."""
        cb = CircuitBreaker(failure_threshold=3)

        def failing_func():
            raise ValueError("Test error")

        with pytest.raises(ValueError):
            cb.call(failing_func)

        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 1

    def test_multiple_failures_opens_circuit(self):
        """Test that multiple failures open circuit."""
        cb = CircuitBreaker(failure_threshold=3, timeout=1.0)

        def failing_func():
            raise ValueError("Test error")

        # Fail 3 times
        for _ in range(3):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        assert cb.state == CircuitState.OPEN
        assert cb.is_open
        assert cb.failure_count == 3

    def test_open_circuit_rejects_calls(self):
        """Test that open circuit rejects calls."""
        cb = CircuitBreaker(failure_threshold=2, timeout=1.0)

        def failing_func():
            raise ValueError("Test error")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        # Next call should be rejected with CircuitBreakerError
        with pytest.raises(CircuitBreakerError):
            cb.call(failing_func)


class TestCircuitBreakerRecovery:
    """Test circuit breaker recovery mechanism."""

    def test_half_open_after_timeout(self):
        """Test that circuit enters HALF_OPEN after timeout."""
        cb = CircuitBreaker(failure_threshold=2, timeout=0.1)

        def failing_func():
            raise ValueError("Test error")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        assert cb.state == CircuitState.OPEN

        # Wait for timeout
        time.sleep(0.15)

        # Next call should enter HALF_OPEN
        with pytest.raises(ValueError):
            cb.call(failing_func)

        # State should have transitioned through HALF_OPEN back to OPEN
        assert cb.state == CircuitState.OPEN

    def test_recovery_on_success(self):
        """Test that successful call in HALF_OPEN closes circuit."""
        cb = CircuitBreaker(failure_threshold=2, timeout=0.1)

        call_count = [0]

        def conditional_func():
            call_count[0] += 1
            if call_count[0] <= 2:
                raise ValueError("Fail")
            return "success"

        # Open the circuit (2 failures)
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(conditional_func)

        assert cb.state == CircuitState.OPEN

        # Wait for timeout
        time.sleep(0.15)

        # Successful call should close circuit
        result = cb.call(conditional_func)
        assert result == "success"
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0

    def test_manual_reset(self):
        """Test manual circuit reset."""
        cb = CircuitBreaker(failure_threshold=2)

        def failing_func():
            raise ValueError("Test error")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        assert cb.state == CircuitState.OPEN

        # Manual reset
        cb.reset()

        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0


class TestCircuitBreakerDecorator:
    """Test circuit breaker decorator."""

    def test_decorator_basic_usage(self):
        """Test basic decorator usage."""
        @circuit_breaker(failure_threshold=3, timeout=1.0)
        def test_func():
            return "success"

        result = test_func()
        assert result == "success"

    def test_decorator_opens_on_failures(self):
        """Test that decorator opens circuit on failures."""
        @circuit_breaker(failure_threshold=2, timeout=1.0)
        def failing_func():
            raise ValueError("Error")

        # Fail twice to open circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                failing_func()

        # Third call should be circuit breaker error
        with pytest.raises(CircuitBreakerError):
            failing_func()

    def test_decorator_exposes_breaker(self):
        """Test that decorator exposes circuit breaker."""
        @circuit_breaker(failure_threshold=3)
        def test_func():
            return "success"

        assert hasattr(test_func, 'circuit_breaker')
        assert isinstance(test_func.circuit_breaker, CircuitBreaker)

    def test_decorator_preserves_function_metadata(self):
        """Test that decorator preserves function metadata."""
        @circuit_breaker()
        def documented_func():
            """This function has documentation."""
            return "success"

        assert documented_func.__doc__ == "This function has documentation."


class TestCircuitBreakerEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_zero_failure_threshold(self):
        """Test with zero failure threshold (immediate open)."""
        cb = CircuitBreaker(failure_threshold=0)

        def failing_func():
            raise ValueError("Error")

        # Circuit should open immediately
        with pytest.raises(ValueError):
            cb.call(failing_func)

        # Next call should be rejected
        with pytest.raises(CircuitBreakerError):
            cb.call(failing_func)

    def test_very_short_timeout(self):
        """Test with very short timeout."""
        cb = CircuitBreaker(failure_threshold=1, timeout=0.01)

        def failing_func():
            raise ValueError("Error")

        # Open circuit
        with pytest.raises(ValueError):
            cb.call(failing_func)

        # Wait for timeout
        time.sleep(0.02)

        # Should enter HALF_OPEN
        with pytest.raises(ValueError):
            cb.call(failing_func)

    def test_specific_exception_type(self):
        """Test filtering by exception type."""
        cb = CircuitBreaker(
            failure_threshold=2,
            expected_exception=ValueError
        )

        def mixed_exceptions(fail_type):
            if fail_type == "value":
                raise ValueError("Value error")
            elif fail_type == "type":
                raise TypeError("Type error")
            return "success"

        # ValueError should count
        with pytest.raises(ValueError):
            cb.call(mixed_exceptions, "value")

        assert cb.failure_count == 1

        # TypeError should not count (but still raises)
        with pytest.raises(TypeError):
            cb.call(mixed_exceptions, "type")

        assert cb.failure_count == 1  # Still 1
        assert cb.state == CircuitState.CLOSED


class TestCircuitBreakerIntegration:
    """Test circuit breaker in realistic scenarios."""

    def test_protecting_external_api_call(self):
        """Test protecting external API call."""
        api_call_count = [0]

        @circuit_breaker(failure_threshold=3, timeout=0.1)
        def call_external_api():
            api_call_count[0] += 1
            if api_call_count[0] <= 3:
                raise ConnectionError("API unavailable")
            return {"status": "ok"}

        # First 3 calls fail
        for _ in range(3):
            with pytest.raises(ConnectionError):
                call_external_api()

        # Circuit is now open
        assert call_external_api.circuit_breaker.is_open

        # Next calls are rejected without hitting API
        initial_count = api_call_count[0]
        with pytest.raises(CircuitBreakerError):
            call_external_api()

        assert api_call_count[0] == initial_count  # No new API call

    def test_gradual_recovery(self):
        """Test gradual recovery with intermittent success."""
        call_count = [0]
        success_threshold = 3  # Reduced to account for actual number of calls

        @circuit_breaker(failure_threshold=2, timeout=0.1)
        def flaky_service():
            call_count[0] += 1
            if call_count[0] < success_threshold:
                raise ValueError("Flaky")
            return "recovered"

        # Fail to open circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                flaky_service()

        assert flaky_service.circuit_breaker.is_open

        # Wait for timeout - this will be the 3rd call that succeeds
        time.sleep(0.15)
        result = flaky_service()

        assert result == "recovered"
        assert flaky_service.circuit_breaker.is_closed
