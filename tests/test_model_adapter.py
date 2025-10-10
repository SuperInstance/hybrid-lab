"""
Unit tests for ModelAdapter class.

Tests verify that ModelAdapter correctly routes requests to different providers
and returns responses with the expected shape.
"""

import os
import pytest
from backend.app.model_adapter import ModelAdapter, ModelProvider


class TestModelAdapterInitialization:
    """Test ModelAdapter initialization and provider selection."""

    def test_default_provider_is_local(self):
        """Test that default provider is 'local'."""
        adapter = ModelAdapter()
        assert adapter.provider == ModelProvider.LOCAL

    def test_provider_from_constructor(self):
        """Test setting provider via constructor."""
        adapter = ModelAdapter(provider="openai")
        assert adapter.provider == ModelProvider.OPENAI

        adapter = ModelAdapter(provider="anthropic")
        assert adapter.provider == ModelProvider.ANTHROPIC

    def test_provider_from_env_variable(self, monkeypatch):
        """Test setting provider via MODEL_PROVIDER env variable."""
        monkeypatch.setenv("MODEL_PROVIDER", "gemini")
        adapter = ModelAdapter()
        assert adapter.provider == ModelProvider.GEMINI

    def test_invalid_provider_raises_error(self):
        """Test that invalid provider raises ValueError."""
        with pytest.raises(ValueError):
            ModelAdapter(provider="invalid_provider")


class TestGenerateText:
    """Test generate_text method for all providers."""

    @pytest.mark.asyncio
    async def test_generate_text_local(self):
        """Test generate_text with local provider."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.generate_text("Hello, world!")

        # Verify response shape
        assert isinstance(result, dict)
        assert "text" in result
        assert "model" in result
        assert "provider" in result
        assert "usage" in result

        # Verify content
        assert result["provider"] == "local"
        assert isinstance(result["text"], str)
        assert len(result["text"]) > 0

    @pytest.mark.asyncio
    async def test_generate_text_openai(self):
        """Test generate_text with OpenAI provider."""
        adapter = ModelAdapter(provider="openai")
        result = await adapter.generate_text("Tell me a joke")

        # Verify response shape
        assert isinstance(result, dict)
        assert "text" in result
        assert "model" in result
        assert "provider" in result
        assert "usage" in result

        # Verify content
        assert result["provider"] == "openai"
        assert "prompt_tokens" in result["usage"]
        assert "completion_tokens" in result["usage"]

    @pytest.mark.asyncio
    async def test_generate_text_anthropic(self):
        """Test generate_text with Anthropic provider."""
        adapter = ModelAdapter(provider="anthropic")
        result = await adapter.generate_text("Explain quantum computing")

        # Verify response shape
        assert isinstance(result, dict)
        assert "text" in result
        assert "model" in result
        assert "provider" in result
        assert "usage" in result

        # Verify content
        assert result["provider"] == "anthropic"

    @pytest.mark.asyncio
    async def test_generate_text_gemini(self):
        """Test generate_text with Gemini provider."""
        adapter = ModelAdapter(provider="gemini")
        result = await adapter.generate_text("What is AI?")

        # Verify response shape
        assert isinstance(result, dict)
        assert "text" in result
        assert "model" in result
        assert "provider" in result
        assert "usage" in result

        # Verify content
        assert result["provider"] == "gemini"

    @pytest.mark.asyncio
    async def test_generate_text_with_model_hint(self):
        """Test generate_text with model_hint parameter."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.generate_text(
            "Hello",
            model_hint="custom-model-v1"
        )

        assert "model" in result
        assert result["model"] == "custom-model-v1"

    @pytest.mark.asyncio
    async def test_generate_text_with_kwargs(self):
        """Test generate_text with additional kwargs."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.generate_text(
            "Test prompt",
            temperature=0.9,
            max_tokens=500
        )

        # Should not raise errors with additional kwargs
        assert isinstance(result, dict)
        assert "text" in result


class TestStreamText:
    """Test stream_text method for all providers."""

    @pytest.mark.asyncio
    async def test_stream_text_local(self):
        """Test stream_text with local provider."""
        adapter = ModelAdapter(provider="local")
        chunks = []

        async for chunk in adapter.stream_text("Stream this text"):
            assert isinstance(chunk, dict)
            assert "text" in chunk
            assert "done" in chunk
            chunks.append(chunk)

        # Verify we got at least one chunk
        assert len(chunks) > 0

        # Verify last chunk has done=True
        assert chunks[-1]["done"] is True

    @pytest.mark.asyncio
    async def test_stream_text_openai(self):
        """Test stream_text with OpenAI provider."""
        adapter = ModelAdapter(provider="openai")
        chunks = []

        async for chunk in adapter.stream_text("Stream test"):
            assert isinstance(chunk, dict)
            assert "text" in chunk
            assert "done" in chunk
            chunks.append(chunk)

        assert len(chunks) > 0
        assert chunks[-1]["done"] is True

    @pytest.mark.asyncio
    async def test_stream_text_anthropic(self):
        """Test stream_text with Anthropic provider."""
        adapter = ModelAdapter(provider="anthropic")
        chunks = []

        async for chunk in adapter.stream_text("Stream test"):
            chunks.append(chunk)

        assert len(chunks) > 0
        assert chunks[-1]["done"] is True

    @pytest.mark.asyncio
    async def test_stream_text_gemini(self):
        """Test stream_text with Gemini provider."""
        adapter = ModelAdapter(provider="gemini")
        chunks = []

        async for chunk in adapter.stream_text("Stream test"):
            chunks.append(chunk)

        assert len(chunks) > 0
        assert chunks[-1]["done"] is True

    @pytest.mark.asyncio
    async def test_stream_text_with_model_hint(self):
        """Test stream_text with model_hint parameter."""
        adapter = ModelAdapter(provider="local")
        chunks = []

        async for chunk in adapter.stream_text(
            "Test",
            model_hint="streaming-model"
        ):
            chunks.append(chunk)

        assert len(chunks) > 0


class TestCallTool:
    """Test call_tool method."""

    @pytest.mark.asyncio
    async def test_call_tool_basic(self):
        """Test basic tool calling."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.call_tool(
            "search_web",
            {"query": "latest AI news"}
        )

        # Verify response shape
        assert isinstance(result, dict)
        assert "result" in result
        assert "tool_name" in result
        assert "success" in result
        assert "provider" in result

        # Verify content
        assert result["tool_name"] == "search_web"
        assert isinstance(result["success"], bool)

    @pytest.mark.asyncio
    async def test_call_tool_different_providers(self):
        """Test tool calling with different providers."""
        for provider in ["local", "openai", "anthropic", "gemini"]:
            adapter = ModelAdapter(provider=provider)
            result = await adapter.call_tool(
                "calculator",
                {"operation": "add", "a": 5, "b": 3}
            )

            assert result["tool_name"] == "calculator"
            assert result["provider"] == provider

    @pytest.mark.asyncio
    async def test_call_tool_empty_payload(self):
        """Test tool calling with empty payload."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.call_tool("list_tools", {})

        assert isinstance(result, dict)
        assert "tool_name" in result


class TestProviderRouting:
    """Test provider routing logic."""

    @pytest.mark.asyncio
    async def test_each_provider_returns_correct_identifier(self):
        """Test that each provider returns its own identifier."""
        providers = ["local", "openai", "anthropic", "gemini"]

        for provider_name in providers:
            adapter = ModelAdapter(provider=provider_name)
            result = await adapter.generate_text("test")
            assert result["provider"] == provider_name

    @pytest.mark.asyncio
    async def test_provider_isolation(self):
        """Test that providers are properly isolated."""
        local_adapter = ModelAdapter(provider="local")
        openai_adapter = ModelAdapter(provider="openai")

        local_result = await local_adapter.generate_text("test")
        openai_result = await openai_adapter.generate_text("test")

        assert local_result["provider"] == "local"
        assert openai_result["provider"] == "openai"


class TestResponseShape:
    """Test that all responses have the expected shape."""

    @pytest.mark.asyncio
    async def test_generate_text_response_has_required_fields(self):
        """Test that generate_text response has all required fields."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.generate_text("test")

        required_fields = ["text", "model", "provider", "usage"]
        for field in required_fields:
            assert field in result, f"Missing required field: {field}"

    @pytest.mark.asyncio
    async def test_usage_field_structure(self):
        """Test that usage field has correct structure."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.generate_text("test")

        assert isinstance(result["usage"], dict)
        assert "prompt_tokens" in result["usage"]
        assert "completion_tokens" in result["usage"]

    @pytest.mark.asyncio
    async def test_stream_chunk_has_required_fields(self):
        """Test that stream chunks have required fields."""
        adapter = ModelAdapter(provider="local")

        async for chunk in adapter.stream_text("test"):
            assert "text" in chunk
            assert "done" in chunk
            assert isinstance(chunk["done"], bool)
            break  # Just test first chunk

    @pytest.mark.asyncio
    async def test_tool_response_has_required_fields(self):
        """Test that tool response has required fields."""
        adapter = ModelAdapter(provider="local")
        result = await adapter.call_tool("test_tool", {})

        required_fields = ["result", "tool_name", "success", "provider"]
        for field in required_fields:
            assert field in result, f"Missing required field: {field}"
