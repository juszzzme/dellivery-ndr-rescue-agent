"""Google Gemini async LLM provider using header-only `x-goog-api-key` auth & native JSON mode."""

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

_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
_JSON_REPAIR_PROMPT = (
    "Your previous output was not valid JSON matching the required schema. "
    "Return ONLY a single valid JSON object with no markdown fences or extra text."
)


class GeminiProvider(LLMProvider):
    """Async HTTP client for Google Gemini `generateContent` API."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        timeout_seconds: float = 10.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.model_name = model
        self._timeout = timeout_seconds
        self._external_client = http_client

    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def _generate(
        self,
        system_prompt: str,
        contents: list[dict[str, Any]],
        *,
        temperature: float,
        max_output_tokens: int,
        json_mode: bool,
    ) -> tuple[str, UsageStats]:
        if not self.is_configured():
            raise LLMProviderError("Gemini API key is not configured.")

        # Security invariant: pass API key strictly via header (`x-goog-api-key`),
        # NEVER as `?key=...` query param so URL logs/tracebacks cannot leak credentials.
        url = f"{_GEMINI_BASE_URL}/{self.model_name}:generateContent"
        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        generation_config: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
        }
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": generation_config,
        }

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
                raise LLMProviderError(f"Gemini request timed out after {self._timeout}s") from exc
            except httpx.HTTPError as exc:
                raise LLMProviderError(f"Gemini network error: {scrub_text_pii(str(exc))}") from exc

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
                    f"Gemini quota/credit exhausted (HTTP {response.status_code})"
                )
            raise LLMProviderError(f"Gemini HTTP {response.status_code}: {body_preview}")

        try:
            data = response.json()
            parts = data["candidates"][0]["content"]["parts"]
            content = "".join(str(p.get("text") or "") for p in parts)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Gemini returned unexpected response structure.") from exc

        usage_raw = data.get("usageMetadata") or {}
        prompt_tokens = int(usage_raw.get("promptTokenCount") or 0)
        cached_tokens = int(usage_raw.get("cachedContentTokenCount") or 0)
        completion_tokens = int(usage_raw.get("candidatesTokenCount") or 0)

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
        return strip_think_blocks(content), usage

    async def extract(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[ExtractionResult, UsageStats]:
        contents = [{"role": "user", "parts": [{"text": user_prompt}]}]
        raw_text, usage = await self._generate(
            system_prompt,
            contents,
            temperature=0.0,
            max_output_tokens=300,
            json_mode=True,
        )
        try:
            parsed = ExtractionResult.model_validate_json(extract_json_object(raw_text))
            return parsed, usage
        except ValidationError:
            repair_contents = [
                *contents,
                {"role": "model", "parts": [{"text": raw_text[:400]}]},
                {"role": "user", "parts": [{"text": _JSON_REPAIR_PROMPT}]},
            ]
            repaired_text, usage2 = await self._generate(
                system_prompt,
                repair_contents,
                temperature=0.0,
                max_output_tokens=300,
                json_mode=True,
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
                raise LLMProviderError("Gemini returned invalid JSON after schema repair.") from exc

    async def draft_reply(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, UsageStats]:
        contents = [{"role": "user", "parts": [{"text": user_prompt}]}]
        return await self._generate(
            system_prompt,
            contents,
            temperature=0.3,
            max_output_tokens=220,
            json_mode=False,
        )
