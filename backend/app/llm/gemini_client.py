import asyncio
import os
import time
import logging
from typing import Dict, Any, Optional, AsyncGenerator

from app.core.config import settings

logger = logging.getLogger("docmind.llm.gemini")


class GeminiUnavailableError(Exception):
    """Raised when the Gemini API is unconfigured, unreachable, or returns an error."""
    pass


class GeminiClient:
    """Official Google Gen AI SDK client for optional online RAG generation.

    Strictly honors privacy barriers: document passages are NEVER sent
    without explicit user consent.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        default_model: Optional[str] = None,
    ):
        self._api_key = api_key or settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
        self.default_model = default_model or settings.GEMINI_MODEL or "gemini-2.5-flash"
        self._client = None

    @property
    def is_configured(self) -> bool:
        """Returns True if a non-empty API key is configured."""
        key = self._api_key or os.getenv("GEMINI_API_KEY")
        return bool(key and key.strip())

    def get_client(self):
        """Initializes and returns the official Google Gen AI Client."""
        if not self.is_configured:
            raise GeminiUnavailableError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in your .env file or environment variables."
            )

        if self._client is None:
            try:
                from google import genai
                current_key = self._api_key or os.getenv("GEMINI_API_KEY")
                self._client = genai.Client(api_key=current_key)
            except Exception as e:
                logger.error("Failed to initialize Google Gen AI Client: %s", str(e))
                raise GeminiUnavailableError(f"Failed to initialize Google Gen AI SDK: {str(e)}")

        return self._client

    def check_health(self) -> Dict[str, Any]:
        """Returns the configuration status of the online Gemini integration."""
        configured = self.is_configured
        return {
            "provider": "google-gemini",
            "is_configured": configured,
            "model": self.default_model,
            "privacy_notice": (
                "Online Mode: When enabled with explicit user consent, only the top retrieved document "
                "passages required for answering are sent to Google's Gemini API over TLS. Your full "
                "document files remain stored locally on your machine."
            ),
            "error": None if configured else "GEMINI_API_KEY is not set in environment.",
        }

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_output_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Synchronously generates a completion from Gemini."""
        client = self.get_client()
        target_model = model or self.default_model
        start_time = time.perf_counter()

        try:
            from google.genai import types
            cfg_kwargs: Dict[str, Any] = {
                "system_instruction": system_prompt,
                "temperature": temperature,
            }
            if max_output_tokens:
                cfg_kwargs["max_output_tokens"] = max_output_tokens

            config = types.GenerateContentConfig(**cfg_kwargs)
            response = client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=config,
            )
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            text = response.text or ""

            return {
                "text": text,
                "model": target_model,
                "eval_count": len(text.split()),
                "prompt_eval_count": len(prompt.split()),
                "total_duration_ms": elapsed_ms,
                "tokens_per_second": round(len(text.split()) / max(elapsed_ms / 1000.0, 0.001), 2),
            }
        except Exception as e:
            logger.error("Gemini content generation failed: %s", str(e))
            raise GeminiUnavailableError(f"Gemini API error: {str(e)}")

    async def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_output_tokens: Optional[int] = None,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> AsyncGenerator[str, None]:
        """Streams response tokens from Gemini using asynchronous streaming."""
        client = self.get_client()
        target_model = model or self.default_model

        try:
            from google.genai import types
            cfg_kwargs: Dict[str, Any] = {
                "system_instruction": system_prompt,
                "temperature": temperature,
            }
            if max_output_tokens:
                cfg_kwargs["max_output_tokens"] = max_output_tokens

            config = types.GenerateContentConfig(**cfg_kwargs)

            async for chunk in await client.aio.models.generate_content_stream(
                model=target_model,
                contents=prompt,
                config=config,
            ):
                if cancel_event is not None and cancel_event.is_set():
                    break
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            logger.error("Gemini streaming failed: %s", str(e))
            raise GeminiUnavailableError(f"Gemini streaming error: {str(e)}")


# Global Gemini client singleton
gemini_client = GeminiClient()
