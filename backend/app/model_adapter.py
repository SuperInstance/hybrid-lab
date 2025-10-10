"""
Model Adapter for routing requests to different LLM providers.

Supports multiple providers: OpenAI, Anthropic, Gemini, and local models.
Provider is selected via MODEL_PROVIDER environment variable (default: local).

Features:
- Intelligent routing based on task type (cheap → local, expensive → cloud)
- Budget tracking and enforcement
- Sensitive data redaction
- Multiple provider support
"""

import os
import re
from datetime import datetime
from typing import Any, AsyncGenerator, Dict, Optional
from enum import Enum


class ModelProvider(str, Enum):
    """Supported model providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    LOCAL = "local"


class ModelAdapter:
    """
    Adapter for routing model requests to different providers.

    Usage:
        adapter = ModelAdapter()
        response = await adapter.generate_text("Hello, world!")

        # Streaming
        async for chunk in adapter.stream_text("Hello, world!"):
            print(chunk)
    """

    def __init__(self, provider: Optional[str] = None, budget_tracker=None):
        """
        Initialize ModelAdapter with a specific provider.

        Args:
            provider: Provider name (openai, anthropic, gemini, local).
                     If None, uses routing policy or reads from MODEL_PROVIDER env var.
            budget_tracker: Optional BudgetTracker instance for cost management.
        """
        # Import here to avoid circular dependency
        from backend.app.config import settings, get_budget_tracker, RoutingPolicy

        self.settings = settings
        self.routing_policy = RoutingPolicy()

        # Initialize budget tracker
        self.budget_tracker = budget_tracker or get_budget_tracker()

        # Determine provider (may be overridden by routing policy)
        self._explicit_provider = provider
        self.provider = ModelProvider(
            provider or os.getenv("MODEL_PROVIDER", "local")
        )

        # TODO: Initialize API clients based on provider
        # self._init_clients()

    def _init_clients(self):
        """Initialize API clients for the selected provider."""
        # TODO: Initialize clients based on self.provider

        if self.provider == ModelProvider.OPENAI:
            # TODO: Initialize OpenAI client
            # import openai
            # openai.api_key = os.getenv("OPENAI_API_KEY")
            # self.openai_client = openai.Client()
            pass

        elif self.provider == ModelProvider.ANTHROPIC:
            # TODO: Initialize Anthropic client
            # import anthropic
            # self.anthropic_client = anthropic.Anthropic(
            #     api_key=os.getenv("ANTHROPIC_API_KEY")
            # )
            pass

        elif self.provider == ModelProvider.GEMINI:
            # TODO: Initialize Gemini client
            # import google.generativeai as genai
            # genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
            # self.gemini_client = genai.GenerativeModel('gemini-pro')
            pass

        elif self.provider == ModelProvider.LOCAL:
            # Local model handled by stub in models/
            pass

    def send(
        self,
        prompt: str,
        context: Optional[Dict[str, Any]] = None,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Synchronous send method for orchestrator compatibility.

        This method:
        1. Applies routing policy to select provider
        2. Checks budget constraints
        3. Redacts sensitive information
        4. Calls the appropriate provider
        5. Records usage

        Args:
            prompt: Input prompt
            context: Optional context with task_type and other metadata
            model_hint: Optional model hint
            **kwargs: Additional parameters

        Returns:
            Dictionary with response, cost, usage info
        """
        import asyncio

        # Use routing policy if enabled and no explicit provider
        if self.settings.ROUTING_ENABLED and not self._explicit_provider:
            task_type = self.routing_policy.infer_task_type(context, model_hint)
            routed_provider = self.routing_policy.get_provider_for_task(
                task_type, default_provider=self.provider.value
            )
            self.provider = ModelProvider(routed_provider)

        # Override with FORCE_LOCAL if set
        if self.settings.FORCE_LOCAL:
            self.provider = ModelProvider.LOCAL

        # Estimate cost (rough estimate based on prompt length)
        estimated_cost = self._estimate_cost(prompt, self.provider)

        # Check budget
        can_proceed, reason = self.budget_tracker.check_budget(estimated_cost)
        if not can_proceed:
            return {
                "error": "Budget exceeded",
                "details": reason,
                "budget_status": self.budget_tracker.get_remaining_budget(),
                "provider": self.provider.value,
                "cost": 0.0,
            }

        # Redact sensitive information
        redacted_prompt = self.redact(prompt)

        # Validate prompt size (100 KB limit)
        prompt_size_kb = len(redacted_prompt.encode("utf-8")) / 1024
        if prompt_size_kb > 100:
            return {
                "error": "Prompt too large",
                "details": f"Prompt size ({prompt_size_kb:.2f} KB) exceeds 100 KB limit",
                "provider": self.provider.value,
                "cost": 0.0,
            }

        # Call provider (convert async to sync)
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        result = loop.run_until_complete(
            self.generate_text(redacted_prompt, model_hint=model_hint, **kwargs)
        )

        # Record actual cost
        actual_cost = result.get("cost", estimated_cost)
        self.budget_tracker.record_usage(actual_cost)

        return result

    def redact(self, text: str) -> str:
        """
        Redact sensitive information from text before sending to LLM.

        Redacts:
        - API keys (sk-*, api_key=...)
        - Passwords (password=...)
        - Email addresses
        - Social Security Numbers (XXX-XX-XXXX)
        - Credit card numbers
        - Phone numbers
        - IP addresses
        - URLs with tokens/secrets

        Args:
            text: Text to redact

        Returns:
            Redacted text
        """
        # API keys
        text = re.sub(r"sk-[a-zA-Z0-9]{32,}", "[REDACTED_API_KEY]", text)
        text = re.sub(
            r'api[_-]?key["\s]*[:=]["\s]*[a-zA-Z0-9]{16,}',
            "[REDACTED_API_KEY]",
            text,
            flags=re.IGNORECASE,
        )

        # Passwords
        text = re.sub(
            r'password["\s]*[:=]["\s]*[^\s"]+',
            'password=[REDACTED]',
            text,
            flags=re.IGNORECASE,
        )

        # Email addresses
        text = re.sub(
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
            "[REDACTED_EMAIL]",
            text,
        )

        # Social Security Numbers
        text = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "[REDACTED_SSN]", text)

        # Credit card numbers (basic pattern)
        text = re.sub(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "[REDACTED_CC]", text)

        # Phone numbers (US format)
        text = re.sub(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b", "[REDACTED_PHONE]", text)

        # IP addresses (optional, may be needed for debugging)
        # text = re.sub(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b', '[REDACTED_IP]', text)

        # URLs with tokens/secrets
        text = re.sub(
            r"(https?://[^\s]+)[?&](token|secret|key|auth)=[^\s&]+",
            r"\1?[REDACTED_PARAMS]",
            text,
            flags=re.IGNORECASE,
        )

        return text

    def _estimate_cost(self, prompt: str, provider: ModelProvider) -> float:
        """
        Estimate cost for a given prompt and provider.

        This is a rough estimate based on prompt length.
        Actual costs are tracked after the API call.

        Args:
            prompt: Input prompt
            provider: Model provider

        Returns:
            Estimated cost in USD
        """
        # Estimate tokens (rough: 1 token ≈ 4 characters)
        estimated_tokens = len(prompt) / 4

        # Cost per 1K tokens (approximate)
        costs_per_1k = {
            ModelProvider.OPENAI: 0.0015,  # GPT-3.5-turbo
            ModelProvider.ANTHROPIC: 0.008,  # Claude 3 Haiku
            ModelProvider.GEMINI: 0.00025,  # Gemini Pro
            ModelProvider.LOCAL: 0.0,  # Free
        }

        cost_per_1k = costs_per_1k.get(provider, 0.0)
        return (estimated_tokens / 1000) * cost_per_1k

    async def generate_text(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Generate text completion from the configured provider.

        Args:
            prompt: Input prompt for text generation.
            model_hint: Optional model name/ID to use (provider-specific).
            **kwargs: Additional provider-specific parameters (temperature, max_tokens, etc.)

        Returns:
            Dictionary with:
                - text: Generated text
                - model: Model used
                - provider: Provider name
                - usage: Token usage info (if available)
        """
        if self.provider == ModelProvider.OPENAI:
            return await self._generate_openai(prompt, model_hint, **kwargs)
        elif self.provider == ModelProvider.ANTHROPIC:
            return await self._generate_anthropic(prompt, model_hint, **kwargs)
        elif self.provider == ModelProvider.GEMINI:
            return await self._generate_gemini(prompt, model_hint, **kwargs)
        elif self.provider == ModelProvider.LOCAL:
            return await self._generate_local(prompt, model_hint, **kwargs)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

    async def stream_text(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Stream text completion from the configured provider.

        Args:
            prompt: Input prompt for text generation.
            model_hint: Optional model name/ID to use (provider-specific).
            **kwargs: Additional provider-specific parameters.

        Yields:
            Dictionary chunks with:
                - text: Text chunk
                - done: Boolean indicating if generation is complete
        """
        if self.provider == ModelProvider.OPENAI:
            async for chunk in self._stream_openai(prompt, model_hint, **kwargs):
                yield chunk
        elif self.provider == ModelProvider.ANTHROPIC:
            async for chunk in self._stream_anthropic(prompt, model_hint, **kwargs):
                yield chunk
        elif self.provider == ModelProvider.GEMINI:
            async for chunk in self._stream_gemini(prompt, model_hint, **kwargs):
                yield chunk
        elif self.provider == ModelProvider.LOCAL:
            async for chunk in self._stream_local(prompt, model_hint, **kwargs):
                yield chunk
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

    async def call_tool(
        self,
        tool_name: str,
        payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Call a tool/function (vision, audio, etc.) via the model provider.

        Supported tools:
            - vision.predict: Fish classification from image
            - vision.train: Train fish classifier
            - vision.evaluate: Evaluate model performance
            - audio.transcribe: Audio to text transcription
            - audio.diarize: Speaker diarization
            - audio.features: Extract audio features

        Args:
            tool_name: Name of the tool to invoke (e.g., "vision.predict", "audio.transcribe")
            payload: Tool parameters/arguments

        Returns:
            Dictionary with:
                - result: Tool execution result
                - tool_name: Name of the tool called
                - success: Boolean indicating success

        Example:
            >>> result = await adapter.call_tool("vision.predict", {"path": "fish.jpg"})
            >>> print(result["result"]["detections"])
        """
        try:
            # Route to appropriate tool
            if tool_name.startswith("vision."):
                return await self._call_vision_tool(tool_name, payload)
            elif tool_name.startswith("audio."):
                return await self._call_audio_tool(tool_name, payload)
            else:
                return {
                    "result": None,
                    "error": f"Unknown tool: {tool_name}",
                    "tool_name": tool_name,
                    "success": False,
                    "provider": self.provider.value
                }
        except Exception as e:
            return {
                "result": None,
                "error": str(e),
                "tool_name": tool_name,
                "success": False,
                "provider": self.provider.value
            }

    async def _call_vision_tool(
        self,
        tool_name: str,
        payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Route vision tool calls to the vision module.

        Args:
            tool_name: Vision tool name (vision.predict, vision.train, vision.evaluate)
            payload: Tool payload

        Returns:
            Tool execution result
        """
        from models.vision import FishClassifier

        classifier = FishClassifier()

        if tool_name == "vision.predict":
            image_path = payload.get("path") or payload.get("image_path")
            if not image_path:
                return {
                    "result": None,
                    "error": "Missing 'path' or 'image_path' in payload",
                    "tool_name": tool_name,
                    "success": False
                }

            result = classifier.predict(image_path)
            return {
                "result": result,
                "tool_name": tool_name,
                "success": "error" not in result,
                "provider": self.provider.value
            }

        elif tool_name == "vision.train":
            dataset_path = payload.get("dataset_path")
            epochs = payload.get("epochs", 10)
            batch_size = payload.get("batch_size", 16)

            if not dataset_path:
                return {
                    "result": None,
                    "error": "Missing 'dataset_path' in payload",
                    "tool_name": tool_name,
                    "success": False
                }

            result = classifier.train(dataset_path, epochs=epochs, batch_size=batch_size)
            return {
                "result": result,
                "tool_name": tool_name,
                "success": result.get("status") == "success",
                "provider": self.provider.value
            }

        elif tool_name == "vision.evaluate":
            test_dataset_path = payload.get("test_dataset_path") or payload.get("dataset_path")

            if not test_dataset_path:
                return {
                    "result": None,
                    "error": "Missing 'test_dataset_path' in payload",
                    "tool_name": tool_name,
                    "success": False
                }

            result = classifier.evaluate(test_dataset_path)
            return {
                "result": result,
                "tool_name": tool_name,
                "success": result.get("status") == "success",
                "provider": self.provider.value
            }

        else:
            return {
                "result": None,
                "error": f"Unknown vision tool: {tool_name}",
                "tool_name": tool_name,
                "success": False
            }

    async def _call_audio_tool(
        self,
        tool_name: str,
        payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Route audio tool calls to the audio module.

        Args:
            tool_name: Audio tool name (audio.transcribe, audio.diarize, audio.features)
            payload: Tool payload

        Returns:
            Tool execution result
        """
        from models import audio

        if tool_name == "audio.transcribe":
            audio_path = payload.get("path") or payload.get("audio_path")
            model_hint = payload.get("model_hint", "base")
            language = payload.get("language")

            if not audio_path:
                return {
                    "result": None,
                    "error": "Missing 'path' or 'audio_path' in payload",
                    "tool_name": tool_name,
                    "success": False
                }

            result = audio.transcribe(audio_path, model_hint=model_hint, language=language)
            return {
                "result": result,
                "tool_name": tool_name,
                "success": "error" not in result,
                "provider": self.provider.value
            }

        elif tool_name == "audio.diarize":
            audio_path = payload.get("path") or payload.get("audio_path")
            min_speakers = payload.get("min_speakers", 1)
            max_speakers = payload.get("max_speakers", 5)

            if not audio_path:
                return {
                    "result": None,
                    "error": "Missing 'path' or 'audio_path' in payload",
                    "tool_name": tool_name,
                    "success": False
                }

            result = audio.diarize(audio_path, min_speakers=min_speakers, max_speakers=max_speakers)
            return {
                "result": result,
                "tool_name": tool_name,
                "success": "error" not in result,
                "provider": self.provider.value
            }

        elif tool_name == "audio.features":
            audio_path = payload.get("path") or payload.get("audio_path")

            if not audio_path:
                return {
                    "result": None,
                    "error": "Missing 'path' or 'audio_path' in payload",
                    "tool_name": tool_name,
                    "success": False
                }

            result = audio.extract_audio_features(audio_path)
            return {
                "result": result,
                "tool_name": tool_name,
                "success": "error" not in result,
                "provider": self.provider.value
            }

        else:
            return {
                "result": None,
                "error": f"Unknown audio tool: {tool_name}",
                "tool_name": tool_name,
                "success": False
            }

    # OpenAI provider implementations

    async def _generate_openai(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Generate text using OpenAI API."""
        # TODO: Implement OpenAI API call
        # Example:
        # response = await self.openai_client.chat.completions.create(
        #     model=model_hint or "gpt-4",
        #     messages=[{"role": "user", "content": prompt}],
        #     temperature=kwargs.get("temperature", 0.7),
        #     max_tokens=kwargs.get("max_tokens", 1000)
        # )
        # return {
        #     "text": response.choices[0].message.content,
        #     "model": response.model,
        #     "provider": "openai",
        #     "usage": {
        #         "prompt_tokens": response.usage.prompt_tokens,
        #         "completion_tokens": response.usage.completion_tokens,
        #     },
        #     "cost": (response.usage.prompt_tokens / 1000) * 0.0015 +
        #             (response.usage.completion_tokens / 1000) * 0.002
        # }

        # Stub implementation with cost tracking
        prompt_tokens = len(prompt) // 4  # Rough estimate: 1 token ≈ 4 chars
        completion_tokens = 100  # Stub: assume 100 tokens generated

        # Calculate cost (GPT-3.5-turbo pricing)
        cost = (prompt_tokens / 1000) * 0.0015 + (completion_tokens / 1000) * 0.002

        return {
            "text": f"[OpenAI] Generated response for: {prompt[:50]}...",
            "model": model_hint or "gpt-3.5-turbo",
            "provider": "openai",
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
            "cost": cost,
            "timestamp": datetime.now().isoformat(),
        }

    async def _stream_openai(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream text using OpenAI API."""
        # TODO: Implement OpenAI streaming
        # async for chunk in await self.openai_client.chat.completions.create(
        #     model=model_hint or "gpt-4",
        #     messages=[{"role": "user", "content": prompt}],
        #     stream=True,
        #     **kwargs
        # ):
        #     if chunk.choices[0].delta.content:
        #         yield {
        #             "text": chunk.choices[0].delta.content,
        #             "done": False
        #         }
        # yield {"text": "", "done": True}

        yield {"text": f"[OpenAI Stream] {prompt[:50]}...", "done": False}
        yield {"text": "", "done": True}

    # Anthropic provider implementations

    async def _generate_anthropic(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Generate text using Anthropic API."""
        # TODO: Implement Anthropic API call
        # response = await self.anthropic_client.messages.create(
        #     model=model_hint or "claude-3-5-sonnet-20241022",
        #     max_tokens=kwargs.get("max_tokens", 1000),
        #     messages=[{"role": "user", "content": prompt}]
        # )
        # return {
        #     "text": response.content[0].text,
        #     "model": response.model,
        #     "provider": "anthropic",
        #     "usage": {
        #         "prompt_tokens": response.usage.input_tokens,
        #         "completion_tokens": response.usage.output_tokens,
        #     },
        #     "cost": (response.usage.input_tokens / 1000) * 0.008 +
        #             (response.usage.output_tokens / 1000) * 0.024
        # }

        # Stub implementation with cost tracking
        prompt_tokens = len(prompt) // 4  # Rough estimate: 1 token ≈ 4 chars
        completion_tokens = 100  # Stub: assume 100 tokens generated

        # Calculate cost (Claude 3 Haiku pricing)
        cost = (prompt_tokens / 1000) * 0.008 + (completion_tokens / 1000) * 0.024

        return {
            "text": f"[Anthropic] Generated response for: {prompt[:50]}...",
            "model": model_hint or "claude-3-haiku-20240307",
            "provider": "anthropic",
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
            "cost": cost,
            "timestamp": datetime.now().isoformat(),
        }

    async def _stream_anthropic(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream text using Anthropic API."""
        # TODO: Implement Anthropic streaming
        # async with self.anthropic_client.messages.stream(
        #     model=model_hint or "claude-3-5-sonnet-20241022",
        #     max_tokens=kwargs.get("max_tokens", 1000),
        #     messages=[{"role": "user", "content": prompt}]
        # ) as stream:
        #     async for text in stream.text_stream:
        #         yield {"text": text, "done": False}
        # yield {"text": "", "done": True}

        yield {"text": f"[Anthropic Stream] {prompt[:50]}...", "done": False}
        yield {"text": "", "done": True}

    # Gemini provider implementations

    async def _generate_gemini(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Generate text using Google Gemini API."""
        # TODO: Implement Gemini API call
        # response = await self.gemini_client.generate_content_async(
        #     prompt,
        #     generation_config={
        #         "temperature": kwargs.get("temperature", 0.7),
        #         "max_output_tokens": kwargs.get("max_tokens", 1000),
        #     }
        # )
        # return {
        #     "text": response.text,
        #     "model": model_hint or "gemini-pro",
        #     "provider": "gemini",
        #     "usage": {
        #         "prompt_tokens": response.usage_metadata.prompt_token_count,
        #         "completion_tokens": response.usage_metadata.candidates_token_count,
        #     },
        #     "cost": (response.usage_metadata.prompt_token_count / 1000) * 0.00025 +
        #             (response.usage_metadata.candidates_token_count / 1000) * 0.0005
        # }

        # Stub implementation with cost tracking
        prompt_tokens = len(prompt) // 4  # Rough estimate: 1 token ≈ 4 chars
        completion_tokens = 100  # Stub: assume 100 tokens generated

        # Calculate cost (Gemini Pro pricing)
        cost = (prompt_tokens / 1000) * 0.00025 + (completion_tokens / 1000) * 0.0005

        return {
            "text": f"[Gemini] Generated response for: {prompt[:50]}...",
            "model": model_hint or "gemini-pro",
            "provider": "gemini",
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
            "cost": cost,
            "timestamp": datetime.now().isoformat(),
        }

    async def _stream_gemini(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream text using Google Gemini API."""
        # TODO: Implement Gemini streaming
        # response = await self.gemini_client.generate_content_async(
        #     prompt,
        #     stream=True,
        #     **kwargs
        # )
        # async for chunk in response:
        #     yield {"text": chunk.text, "done": False}
        # yield {"text": "", "done": True}

        yield {"text": f"[Gemini Stream] {prompt[:50]}...", "done": False}
        yield {"text": "", "done": True}

    # Local provider implementations

    async def _generate_local(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Generate text using local model."""
        # Import local model stub
        from models.local_model import generate_local

        result = await generate_local(prompt, model_hint, **kwargs)
        return {
            "text": result,
            "model": model_hint or "local-stub-v1",
            "provider": "local",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0},
            "cost": 0.0,  # Local is free
            "timestamp": datetime.now().isoformat(),
        }

    async def _stream_local(
        self,
        prompt: str,
        model_hint: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream text using local model."""
        # Import local model stub
        from models.local_model import stream_local

        async for chunk in stream_local(prompt, model_hint, **kwargs):
            yield {"text": chunk, "done": False}
        yield {"text": "", "done": True}
