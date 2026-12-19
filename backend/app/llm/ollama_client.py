import asyncio
import json
import logging
import time
from typing import Dict, Any, Optional, AsyncGenerator, List
import httpx

from app.core.config import settings

logger = logging.getLogger("docmind.llm.ollama")


class OllamaUnavailableError(Exception):
    """Raised when the local Ollama daemon cannot be reached or returns an error."""
    pass


class OllamaClient:
    """Client for local CPU-compatible inference through the Ollama HTTP API.

    Uses persistent HTTP connection pooling, keep_alive residency, anti-repetition
    penalties, dynamic output token budgets, and active-request cancellation.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        default_model: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.default_model = default_model or settings.OLLAMA_MODEL
        self.timeout = timeout or settings.OLLAMA_TIMEOUT_SECONDS
        self.num_threads = settings.OLLAMA_NUM_THREADS
        self.num_ctx = settings.OLLAMA_CONTEXT_WINDOW
        self.keep_alive = settings.OLLAMA_KEEP_ALIVE

        self._sync_client: Optional[httpx.Client] = None
        self._async_client: Optional[httpx.AsyncClient] = None
        self._active_cancellations: Dict[str, asyncio.Event] = {}

    def _get_sync_client(self) -> httpx.Client:
        if self._sync_client is None or self._sync_client.is_closed:
            self._sync_client = httpx.Client(
                timeout=httpx.Timeout(self.timeout, connect=5.0),
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._sync_client

    def _get_async_client(self) -> httpx.AsyncClient:
        if self._async_client is None or self._async_client.is_closed:
            self._async_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout, connect=5.0),
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._async_client

    async def close(self) -> None:
        if self._sync_client and not self._sync_client.is_closed:
            self._sync_client.close()
        if self._async_client and not self._async_client.is_closed:
            await self._async_client.aclose()

    def register_cancellation(self, request_id: str) -> asyncio.Event:
        ev = asyncio.Event()
        self._active_cancellations[request_id] = ev
        return ev

    def cancel_request(self, request_id: str) -> bool:
        ev = self._active_cancellations.get(request_id)
        if ev is not None:
            ev.set()
            logger.info("Cancellation signaled for request_id=%s", request_id)
            return True
        return False

    def unregister_cancellation(self, request_id: str) -> None:
        self._active_cancellations.pop(request_id, None)

    def _build_options(
        self,
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        num_ctx: Optional[int] = None,
        num_thread: Optional[int] = None,
        top_p: Optional[float] = None,
        top_k: Optional[int] = None,
        repeat_penalty: Optional[float] = None,
        repeat_last_n: Optional[int] = None,
    ) -> Dict[str, Any]:
        return {
            "temperature": settings.OLLAMA_TEMPERATURE if temperature is None else temperature,
            "top_p": settings.OLLAMA_TOP_P if top_p is None else top_p,
            "top_k": settings.OLLAMA_TOP_K if top_k is None else top_k,
            "repeat_penalty": settings.OLLAMA_REPEAT_PENALTY if repeat_penalty is None else repeat_penalty,
            "repeat_last_n": settings.OLLAMA_REPEAT_LAST_N if repeat_last_n is None else repeat_last_n,
            "num_predict": settings.OLLAMA_NUM_PREDICT if num_predict is None else num_predict,
            "num_ctx": self.num_ctx if num_ctx is None else num_ctx,
            "num_thread": self.num_threads if num_thread is None else num_thread,
        }

    def check_health(self, target_model: Optional[str] = None) -> Dict[str, Any]:
        """Checks if the local Ollama daemon is reachable and verifies model availability."""
        check_model = target_model or self.default_model
        try:
            with httpx.Client(timeout=3.0) as client:
                res = client.get(f"{self.base_url}/api/tags")
                if res.status_code == 200:
                    data = res.json()
                    models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                    model_base = check_model.split(":")[0]
                    is_target_installed = any(
                        m == check_model or m.startswith(f"{model_base}:") or m == model_base
                        for m in models
                    )
                    return {
                        "is_available": True,
                        "base_url": self.base_url,
                        "default_model": self.default_model,
                        "models": models,
                        "target_model_installed": is_target_installed,
                        "error": None if is_target_installed else f"Model '{check_model}' is not pulled in Ollama. Run: ollama pull {check_model}",
                    }
                return {
                    "is_available": False,
                    "base_url": self.base_url,
                    "default_model": self.default_model,
                    "models": [],
                    "target_model_installed": False,
                    "error": f"Ollama HTTP {res.status_code}: {res.text}",
                }
        except Exception as e:
            logger.warning("Ollama daemon unreachable at %s: %s", self.base_url, str(e))
            return {
                "is_available": False,
                "base_url": self.base_url,
                "default_model": self.default_model,
                "models": [],
                "target_model_installed": False,
                "error": f"Ollama service is not running at {self.base_url}. Run 'ollama serve' or start Ollama.",
            }

    async def warmup(self, model: Optional[str] = None) -> bool:
        """Preloads the target model into Ollama RAM without generating tokens."""
        target_model = model or self.default_model
        try:
            client = self._get_async_client()
            payload = {
                "model": target_model,
                "prompt": "",
                "keep_alive": self.keep_alive,
                "options": {
                    "num_ctx": self.num_ctx,
                    "num_thread": self.num_threads,
                },
            }
            res = await client.post(f"{self.base_url}/api/generate", json=payload, timeout=30.0)
            if res.status_code == 200:
                logger.info("Ollama model '%s' warmed up with keep_alive=%s.", target_model, self.keep_alive)
                return True
            return False
        except Exception as e:
            logger.debug("Ollama warmup skipped (daemon offline or busy): %s", str(e))
            return False

    async def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        num_predict: Optional[int] = None,
        num_ctx: Optional[int] = None,
        cancel_event: Optional[asyncio.Event] = None,
        metrics_out: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[str, None]:
        """Asynchronously streams response tokens from Ollama /api/generate with cancellation and telemetry."""
        target_model = model or self.default_model
        payload: Dict[str, Any] = {
            "model": target_model,
            "prompt": prompt,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": self._build_options(
                temperature=temperature,
                num_predict=num_predict,
                num_ctx=num_ctx,
            ),
        }
        if system_prompt:
            payload["system"] = system_prompt

        url = f"{self.base_url}/api/generate"
        t_start = time.perf_counter()
        ttft_ms: Optional[float] = None

        try:
            client = self._get_async_client()
            async with client.stream("POST", url, json=payload) as response:
                if response.status_code != 200:
                    err_body = await response.aread()
                    raise OllamaUnavailableError(
                        f"Ollama error (HTTP {response.status_code}): {err_body.decode('utf-8', errors='ignore')}"
                    )

                async for line in response.aiter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        logger.info("Aborting Ollama stream on cancellation signal.")
                        break
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        token = chunk.get("response", "")
                        if token:
                            if ttft_ms is None:
                                ttft_ms = round((time.perf_counter() - t_start) * 1000, 1)
                            yield token
                        if chunk.get("done", False):
                            if metrics_out is not None:
                                eval_count = int(chunk.get("eval_count", 0) or 0)
                                eval_dur_ns = int(chunk.get("eval_duration", 0) or 0)
                                load_dur_ns = int(chunk.get("load_duration", 0) or 0)
                                prompt_count = int(chunk.get("prompt_eval_count", 0) or 0)
                                tps = round(eval_count / (eval_dur_ns / 1e9), 2) if eval_dur_ns > 0 else 0.0
                                metrics_out.update({
                                    "ttft_ms": ttft_ms or 0.0,
                                    "load_duration_ms": round(load_dur_ns / 1e6, 1),
                                    "prompt_eval_count": prompt_count,
                                    "eval_count": eval_count,
                                    "tokens_per_second": tps,
                                    "done_reason": chunk.get("done_reason", "stop"),
                                })
                            break
                    except json.JSONDecodeError:
                        continue
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            logger.error("Failed to connect to Ollama at %s: %s", url, str(e))
            raise OllamaUnavailableError(
                f"Cannot connect to local Ollama service at {self.base_url}. Please ensure 'ollama serve' is running."
            )
        except httpx.ReadTimeout as e:
            logger.error("Ollama stream read timeout: %s", str(e))
            raise OllamaUnavailableError(
                "Ollama timed out while generating on CPU. Try Fast Mode or a shorter prompt."
            )
        except OllamaUnavailableError:
            raise
        except Exception as e:
            logger.error("Error during Ollama generation stream: %s", str(e))
            raise OllamaUnavailableError(str(e))

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        num_predict: Optional[int] = None,
        num_ctx: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Synchronously generates a complete completion from Ollama."""
        target_model = model or self.default_model
        payload: Dict[str, Any] = {
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": self._build_options(
                temperature=temperature,
                num_predict=num_predict,
                num_ctx=num_ctx,
            ),
        }
        if system_prompt:
            payload["system"] = system_prompt

        url = f"{self.base_url}/api/generate"

        try:
            client = self._get_sync_client()
            res = client.post(url, json=payload)
            if res.status_code != 200:
                raise OllamaUnavailableError(f"Ollama HTTP {res.status_code}: {res.text}")
            data = res.json()
            eval_count = int(data.get("eval_count", 0) or 0)
            eval_dur_ns = int(data.get("eval_duration", 0) or 0)
            load_dur_ns = int(data.get("load_duration", 0) or 0)
            tps = round(eval_count / (eval_dur_ns / 1e9), 2) if eval_dur_ns > 0 else 0.0

            return {
                "text": data.get("response", ""),
                "model": target_model,
                "eval_count": eval_count,
                "prompt_eval_count": int(data.get("prompt_eval_count", 0) or 0),
                "total_duration_ms": round(data.get("total_duration", 0) / 1_000_000, 2),
                "load_duration_ms": round(load_dur_ns / 1_000_000, 2),
                "tokens_per_second": tps,
                "done_reason": data.get("done_reason", "stop"),
            }
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            raise OllamaUnavailableError(
                f"Cannot connect to local Ollama service at {self.base_url}. Please ensure 'ollama serve' is running."
            )
        except httpx.ReadTimeout:
            raise OllamaUnavailableError(
                "Ollama timed out while generating on CPU. Try Fast Mode or a shorter prompt."
            )
        except OllamaUnavailableError:
            raise
        except Exception as e:
            raise OllamaUnavailableError(str(e))


# Global Ollama client instance
ollama_client = OllamaClient()
