"""
Model adapter stub for orchestrator.

This is a simplified pluggable adapter that sends prompts to LLM providers.
For now, it returns deterministic placeholder responses.

Safety constraints:
- Files larger than 32 KB are rejected
- Prompts are redacted for sensitive information before sending
"""

import re
from typing import Dict, Any, Optional
from datetime import datetime


class ModelAdapter:
    """
    Pluggable model adapter for sending prompts to LLM providers.

    Currently a stub that returns deterministic responses.
    Swap this for real provider implementations in production.
    """

    def __init__(self, provider: str = "local", api_key: Optional[str] = None):
        """
        Initialize the model adapter.

        Args:
            provider: Provider name ("local", "openai", "anthropic", "gemini")
            api_key: API key for the provider (optional for local)
        """
        self.provider = provider
        self.api_key = api_key

    def send(
        self,
        prompt: str,
        context: Optional[Dict[str, Any]] = None,
        model_hint: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Send a prompt to the LLM provider.

        Args:
            prompt: The prompt text to send
            context: Additional context (files, metadata, etc.)
            model_hint: Specific model to use

        Returns:
            Dictionary with:
                - text: Model response text
                - model: Model used
                - provider: Provider name
                - usage: Token usage info
                - cost: Estimated cost

        Safety:
            - Prompts are redacted for sensitive info
            - Files > 32 KB are rejected
        """
        # Validate prompt size
        prompt_size_kb = len(prompt.encode('utf-8')) / 1024
        if prompt_size_kb > 100:  # 100 KB limit
            return {
                "error": f"Prompt too large: {prompt_size_kb:.1f} KB (max 100 KB)",
                "text": "",
                "model": model_hint or f"{self.provider}-unknown",
                "provider": self.provider,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "cost": 0.0
            }

        # Redact sensitive information
        redacted_prompt = self.redact(prompt)

        # Validate context files
        if context and "files" in context:
            for file_info in context["files"]:
                file_size_kb = file_info.get("size_kb", 0)
                if file_size_kb > 32:
                    return {
                        "error": f"File too large: {file_info.get('name')} ({file_size_kb} KB, max 32 KB)",
                        "text": "",
                        "model": model_hint or f"{self.provider}-unknown",
                        "provider": self.provider,
                        "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                        "cost": 0.0
                    }

        # Stub: Return deterministic response
        if self.provider == "local":
            return self._send_local(redacted_prompt, context, model_hint)
        elif self.provider == "openai":
            return self._send_openai(redacted_prompt, context, model_hint)
        elif self.provider == "anthropic":
            return self._send_anthropic(redacted_prompt, context, model_hint)
        else:
            return {
                "error": f"Unknown provider: {self.provider}",
                "text": "",
                "model": "unknown",
                "provider": self.provider,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "cost": 0.0
            }

    def redact(self, text: str) -> str:
        """
        Redact sensitive information from text before sending to LLM.

        Removes:
            - API keys (patterns like sk-*, api_key=*, etc.)
            - Passwords
            - Email addresses
            - Credit card numbers
            - SSNs

        Args:
            text: Text to redact

        Returns:
            Redacted text with sensitive info replaced with [REDACTED]
        """
        # API keys
        text = re.sub(r'sk-[a-zA-Z0-9]{32,}', '[REDACTED_API_KEY]', text)
        text = re.sub(r'api[_-]?key["\s]*[:=]["\s]*[a-zA-Z0-9]{16,}', '[REDACTED_API_KEY]', text, flags=re.IGNORECASE)

        # Passwords
        text = re.sub(r'password["\s]*[:=]["\s]*[^\s"]+', 'password=[REDACTED]', text, flags=re.IGNORECASE)

        # Email addresses
        text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '[REDACTED_EMAIL]', text)

        # Credit cards (simple pattern)
        text = re.sub(r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b', '[REDACTED_CC]', text)

        # SSN
        text = re.sub(r'\b\d{3}-\d{2}-\d{4}\b', '[REDACTED_SSN]', text)

        return text

    def _send_local(
        self,
        prompt: str,
        context: Optional[Dict[str, Any]],
        model_hint: Optional[str]
    ) -> Dict[str, Any]:
        """Local stub implementation."""
        response_text = f"""Based on the task described, here is a plan:

1. Analyze the requirements and constraints
2. Identify the necessary changes to implement
3. Create a patch with the suggested modifications
4. Run tests to verify the changes
5. Submit for review

This is a stub response from the local model adapter.
Actual implementation: {context.get('task_type', 'general')} task processing.
"""

        return {
            "text": response_text,
            "model": model_hint or "local-stub-v1",
            "provider": "local",
            "usage": {
                "prompt_tokens": len(prompt.split()),
                "completion_tokens": len(response_text.split())
            },
            "cost": 0.0,
            "timestamp": datetime.now().isoformat()
        }

    def _send_openai(
        self,
        prompt: str,
        context: Optional[Dict[str, Any]],
        model_hint: Optional[str]
    ) -> Dict[str, Any]:
        """OpenAI stub implementation."""
        # TODO: Implement real OpenAI API call
        # from openai import OpenAI
        # client = OpenAI(api_key=self.api_key)
        # response = client.chat.completions.create(...)

        return {
            "text": "OpenAI stub response - implement real API call here",
            "model": model_hint or "gpt-4",
            "provider": "openai",
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            "cost": 0.015,  # Estimated
            "timestamp": datetime.now().isoformat()
        }

    def _send_anthropic(
        self,
        prompt: str,
        context: Optional[Dict[str, Any]],
        model_hint: Optional[str]
    ) -> Dict[str, Any]:
        """Anthropic stub implementation."""
        # TODO: Implement real Anthropic API call
        # import anthropic
        # client = anthropic.Anthropic(api_key=self.api_key)
        # message = client.messages.create(...)

        return {
            "text": "Anthropic stub response - implement real API call here",
            "model": model_hint or "claude-3-5-sonnet-20241022",
            "provider": "anthropic",
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            "cost": 0.010,  # Estimated
            "timestamp": datetime.now().isoformat()
        }
