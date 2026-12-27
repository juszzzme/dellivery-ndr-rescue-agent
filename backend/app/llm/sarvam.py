"""Sarvam AI OpenAI-compatible async LLM provider (`sarvam-105b-conversations`, reasoning off)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
from pydantic import ValidationError

from app.llm.base import (
    ExtractionResult,
    LLMCreditExhaustedError,
    LLMProvider,
    LLMProviderError,
    UsageStats,
    estimate_cost_inr,
    extract_json_object,
    is_credit_exhausted_response,
    strip_think_blocks,
)
from app.safety.pii import scrub_text_pii

_JSON_REPAIR_PROMPT = (
    "Your previous output was not valid JSON matching the required schema. "
    "Return ONLY a single valid JSON object with no markdown fences or extra commentary."
)


class SarvamProvider(LLMProvider):
    """Async HTTP client for Sarvam AI chat completions."""

    provider_name = "sarvam"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.sarvam.ai/v1",
        model: str = "sarvam-105b-conversations",
        timeout_seconds: float = 10.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._base_url = base_url.rstrip("/")
        self.model_name = model
        self._timeout = timeout_seconds
        self._external_client = http_client

    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def _post_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> tuple[str, UsageStats]:
        if not self.is_configured():
            raise LLMProviderError("Sarvam API key is not configured.")

        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        start_ns = time.perf_counter_ns()
        response: httpx.Response | None = None
        for attempt in range(3):
            try:
                if self._external_client is not None:
                    response = await self._external_client.post(
                        url, headers=headers, json=payload, timeout=self._timeout
                    )
                else:
                    async with httpx.AsyncClient(timeout=self._timeout) as client:
                        response = await client.post(url, headers=headers, json=payload)
            except httpx.TimeoutException as exc:
                if attempt < 2:
                    await asyncio.sleep(0.7 * (attempt + 1))
                    continue
                raise LLMProviderError(f"Sarvam request timed out after {self._timeout}s") from exc
            except httpx.HTTPError as exc:
                raise LLMProviderError(f"Sarvam network error: {scrub_text_pii(str(exc))}") from exc

            if (
                response.status_code in (429, 502, 503, 504)
                and not is_credit_exhausted_response(response.status_code, response.text)
                and attempt < 2
            ):
                ra = response.headers.get("Retry-After")
                delay = (
                    min(float(ra), 5.0)
                    if ra and ra.replace(".", "", 1).isdigit()
                    else 0.8 * (attempt + 1)
                )
                await asyncio.sleep(delay)
                continue
            break

        assert response is not None
        latency_ms = max(1, (time.perf_counter_ns() - start_ns) // 1_000_000)

        if response.status_code >= 400:
            body_preview = scrub_text_pii(response.text[:300])
            if is_credit_exhausted_response(response.status_code, response.text):
                raise LLMCreditExhaustedError(
                    f"Sarvam credit/quota exhausted (HTTP {response.status_code})"
                )
            raise LLMProviderError(f"Sarvam HTTP {response.status_code}: {body_preview}")

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Sarvam returned unexpected response structure.") from exc

        usage_raw = data.get("usage") or {}
        prompt_tokens = int(usage_raw.get("prompt_tokens") or 0)
        completion_tokens = int(usage_raw.get("completion_tokens") or 0)
        prompt_details = usage_raw.get("prompt_tokens_details") or {}
        cached_tokens = int(prompt_details.get("cached_tokens") or 0)

        usage = UsageStats(
            provider=self.provider_name,
            model=self.model_name,
            prompt_tokens=prompt_tokens,
            cached_tokens=cached_tokens,
            completion_tokens=completion_tokens,
            cost_inr=estimate_cost_inr(
                self.provider_name,
                self.model_name,
                prompt_tokens,
                cached_tokens,
                completion_tokens,
            ),
            latency_ms=latency_ms,
        )
        return strip_think_blocks(str(content or "")), usage

    async def extract(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[ExtractionResult, UsageStats]:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        raw_text, usage = await self._post_completion(
            messages, temperature=0.0, max_tokens=300, json_mode=True
        )
        try:
            parsed = ExtractionResult.model_validate_json(extract_json_object(raw_text))
            return parsed, usage
        except ValidationError:
            # 1 lightweight schema-repair retry before failing over to fallback provider
            repair_messages = [
                *messages,
                {"role": "assistant", "content": raw_text[:400]},
                {"role": "user", "content": _JSON_REPAIR_PROMPT},
            ]
            repaired_text, usage2 = await self._post_completion(
                repair_messages, temperature=0.0, max_tokens=300, json_mode=True
            )
            combined_usage = UsageStats(
                provider=self.provider_name,
                model=self.model_name,
                prompt_tokens=usage.prompt_tokens + usage2.prompt_tokens,
                cached_tokens=usage.cached_tokens + usage2.cached_tokens,
                completion_tokens=usage.completion_tokens + usage2.completion_tokens,
                cost_inr=usage.cost_inr + usage2.cost_inr,
                latency_ms=usage.latency_ms + usage2.latency_ms,
            )
            try:
                parsed = ExtractionResult.model_validate_json(extract_json_object(repaired_text))
                return parsed, combined_usage
            except ValidationError as exc:
                raise LLMProviderError("Sarvam returned invalid JSON after schema repair.") from exc

    async def draft_reply(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, UsageStats]:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        return await self._post_completion(
            messages, temperature=0.3, max_tokens=220, json_mode=False
        )
