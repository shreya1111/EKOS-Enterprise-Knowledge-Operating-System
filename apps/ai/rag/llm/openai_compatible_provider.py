"""Provider implementation for any OpenAI-compatible Chat Completions API.

Covers: OpenAI, SambaNova, Ollama (OpenAI-compat mode), and OpenRouter -- all
of which expose an `/chat/completions` endpoint compatible with the official
`openai` Python SDK, differing only in `base_url`, `api_key`, and model name.
"""
from typing import List, AsyncIterator, Optional
import time
import httpx

from openai import AsyncOpenAI, APIError, APITimeoutError, APIConnectionError, RateLimitError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from rag.llm.base_provider import (
    BaseLLMProvider, LLMMessage, LLMResponse, LLMStreamChunk, LLMProviderError, ProviderConfigurationError
)
from utils import logger


class OpenAICompatibleProvider(BaseLLMProvider):
    """Generic OpenAI-compatible chat completions provider."""

    def __init__(
        self,
        provider_name: str,
        model: str,
        api_key: str,
        base_url: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        connect_timeout: float = 10.0,
        read_timeout: float = 300.0,
        write_timeout: float = 30.0,
        pool_timeout: float = 30.0,
        max_retries: int = 2,
    ):
        # For backward compatibility, keep the single timeout parameter in parent
        timeout = int(max(read_timeout, write_timeout, connect_timeout, pool_timeout))
        super().__init__(model=model, temperature=temperature, max_tokens=max_tokens, timeout=timeout)
        
        self.provider_name = provider_name
        self.max_retries = max_retries
        
        # Create httpx.Timeout with separate values
        httpx_timeout = httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=write_timeout,
            pool=pool_timeout,
        )
        
        self.client = None
        if not api_key or not api_key.strip() or api_key.strip().startswith("CHANGE_ME"):
            return
        self.client = AsyncOpenAI(
            api_key=api_key.strip(),
            base_url=base_url,
            timeout=httpx_timeout,  # Pass httpx.Timeout object instead of int
        )

    def require_configured(self):
        if self.client is None:
            raise ProviderConfigurationError(self.provider_name)

    def _to_openai_messages(self, messages: List[LLMMessage]) -> List[dict]:
        return [{"role": m.role, "content": m.content} for m in messages]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type((APITimeoutError, APIConnectionError)),
        reraise=True,
    )
    async def generate(self, messages: List[LLMMessage]) -> LLMResponse:
        self.require_configured()
        start = time.perf_counter()

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=self._to_openai_messages(messages),
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
        except (RateLimitError, APIError, APITimeoutError, APIConnectionError) as e:
            error_type = type(e).__name__
            logger.error(
                "LLM generate failed",
                provider=self.provider_name,
                model=self.model,
                error_type=error_type,
                error=type(e).__name__,
            )
            raise LLMProviderError(self.provider_name, f"{error_type}: {type(e).__name__}", original_error=e) from e

        latency_ms = int((time.perf_counter() - start) * 1000)
        choice = response.choices[0]
        usage = response.usage
        
        logger.info(
            "LLM generate completed",
            provider=self.provider_name,
            model=self.model,
            latency_ms=latency_ms,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
        )

        return LLMResponse(
            content=choice.message.content or "",
            model=self.model,
            provider=self.provider_name,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            total_tokens=usage.total_tokens if usage else None,
            latency_ms=latency_ms,
            finish_reason=choice.finish_reason,
        )

    async def stream(self, messages: List[LLMMessage]) -> AsyncIterator[LLMStreamChunk]:
        """Stream response from OpenAI-compatible API with proper timeout and error handling."""
        self.require_configured()
        start_time = time.perf_counter()
        stream_start_time = None
        accumulated = ""
        tokens_yielded = 0
        first_token_received = False
        
        # Retry logic for stream initialization (before first token)
        for attempt in range(self.max_retries + 1):
            try:
                stream = await self.client.chat.completions.create(
                    model=self.model,
                    messages=self._to_openai_messages(messages),
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    stream=True,
                )
                
                # Record when stream starts
                stream_start_time = time.perf_counter()
                
                async for chunk in stream:
                    if not chunk.choices:
                        continue

                    choice = chunk.choices[0]
                    delta = choice.delta.content or ""

                    if delta:
                        if not first_token_received:
                            first_token_received = True
                            time_to_first_token = int((time.perf_counter() - stream_start_time) * 1000)
                            logger.info(
                                "LLM stream first token received",
                                provider=self.provider_name,
                                model=self.model,
                                time_to_first_token_ms=time_to_first_token,
                            )
                        
                        accumulated += delta
                        tokens_yielded += 1
                        yield LLMStreamChunk(delta=delta, accumulated_content=accumulated)

                    if choice.finish_reason:
                        stream_duration = int((time.perf_counter() - stream_start_time) * 1000)
                        logger.info(
                            "LLM stream completed",
                            provider=self.provider_name,
                            model=self.model,
                            stream_duration_ms=stream_duration,
                            tokens_yielded=tokens_yielded,
                            finish_reason=choice.finish_reason,
                        )
                        
                        yield LLMStreamChunk(
                            delta="",
                            is_final=True,
                            finish_reason=choice.finish_reason,
                            accumulated_content=accumulated,
                        )
                        return  # Successful completion
                
                # If we get here, stream ended without finish_reason
                logger.warning(
                    "LLM stream ended without finish_reason",
                    provider=self.provider_name,
                    model=self.model,
                    tokens_yielded=tokens_yielded,
                )
                yield LLMStreamChunk(
                    delta="",
                    is_final=True,
                    finish_reason="stop",
                    accumulated_content=accumulated,
                )
                return
                
            except (APITimeoutError, APIConnectionError) as e:
                # Only retry if no tokens have been yielded yet
                if first_token_received:
                    logger.error(
                        "LLM stream failed after tokens started",
                        provider=self.provider_name,
                        model=self.model,
                        error_type=type(e).__name__,
                        error=type(e).__name__,
                        tokens_yielded=tokens_yielded,
                    )
                    raise LLMProviderError(
                        self.provider_name,
                        f"Stream failed after {tokens_yielded} tokens: {type(e).__name__}",
                        original_error=e
                    ) from e
                
                # Retry logic for initialization failures
                if attempt < self.max_retries:
                    retry_delay = 2 ** attempt  # Exponential backoff
                    logger.warning(
                        "LLM stream initialization failed, retrying",
                        provider=self.provider_name,
                        model=self.model,
                        attempt=attempt + 1,
                        max_retries=self.max_retries,
                        retry_delay=retry_delay,
                        error_type=type(e).__name__,
                    )
                    import asyncio
                    await asyncio.sleep(retry_delay)
                    continue
                else:
                    # Max retries exceeded
                    logger.error(
                        "LLM stream initialization failed after retries",
                        provider=self.provider_name,
                        model=self.model,
                        max_retries=self.max_retries,
                        error_type=type(e).__name__,
                        error=type(e).__name__,
                    )
                    raise LLMProviderError(
                        self.provider_name,
                        f"Stream initialization failed after {self.max_retries} retries: {type(e).__name__}",
                        original_error=e
                    ) from e
                    
            except (RateLimitError, APIError) as e:
                # Don't retry rate limits or API errors
                error_type = type(e).__name__
                logger.error(
                    "LLM stream failed with API error",
                    provider=self.provider_name,
                    model=self.model,
                    error_type=error_type,
                    error=type(e).__name__,
                    tokens_yielded=tokens_yielded if first_token_received else 0,
                )
                raise LLMProviderError(
                    self.provider_name,
                    f"{error_type}: {type(e).__name__}",
                    original_error=e
                ) from e
                
            except Exception as e:
                # Catch-all for unexpected errors
                logger.error(
                    "LLM stream failed with unexpected error",
                    provider=self.provider_name,
                    model=self.model,
                    error_type=type(e).__name__,
                    error=type(e).__name__,
                    tokens_yielded=tokens_yielded if first_token_received else 0,
                )
                raise LLMProviderError(
                    self.provider_name,
                    f"Unexpected error: {type(e).__name__}",
                    original_error=e
                ) from e

    async def health_check(self) -> bool:
        if self.client is None:
            return False
        try:
            await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
            )
            return True
        except Exception as e:
            logger.warning("LLM health check failed", provider=self.provider_name, error=type(e).__name__)
            return False
