"""Google Gemini native audio understanding provider (inline <=18MB, Files API >18MB, 429 fallback)."""

from __future__ import annotations

import asyncio
import base64
import random
from pathlib import Path
from typing import Any

import httpx

from .base import AudioProvider

INLINE_LIMIT_BYTES = 18 * 1024 * 1024  # 18 MB safety margin below 20 MB REST inline cap
FALLBACK_STATUS_CODES = {404, 429, 503}


class GeminiRateLimitError(RuntimeError):
    """Raised when Gemini returns HTTP 429 RESOURCE_EXHAUSTED."""


class GeminiAudioProvider(AudioProvider):
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3-flash-preview",
        base_url: str = "https://generativelanguage.googleapis.com",
        fallback_models: list[str] | None = None,
        timeout_sec: float = 90.0,
        transient_retries: int = 1,
        transient_backoff_sec: float = 1.5,
    ) -> None:
        if not api_key:
            raise ValueError("AUDIO_EAR_GEMINI_API_KEY is required for the Gemini provider.")
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = timeout_sec
        self.transient_retries = max(0, transient_retries)
        self.transient_backoff_sec = max(0.0, transient_backoff_sec)

        candidates: list[str] = [model]
        for fb in fallback_models or []:
            fb_clean = fb.strip()
            if fb_clean and fb_clean not in candidates:
                candidates.append(fb_clean)
        self.candidate_models = candidates

    async def listen(
        self,
        audio_path: Path,
        mime_type: str,
        audio_format: str,
        prompt: str,
    ) -> str:
        size = audio_path.stat().st_size
        async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
            if size <= INLINE_LIMIT_BYTES:
                audio_part: dict[str, Any] = {
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": base64.b64encode(audio_path.read_bytes()).decode("ascii"),
                    }
                }
                return await self._generate_with_fallback(client, audio_part, prompt)

            file_name, file_uri = await self._upload_file(client, audio_path, mime_type)
            try:
                audio_part = {
                    "file_data": {
                        "mime_type": mime_type,
                        "file_uri": file_uri,
                    }
                }
                return await self._generate_with_fallback(client, audio_part, prompt)
            finally:
                await self._delete_file(client, file_name)

    async def _generate_with_fallback(
        self,
        client: httpx.AsyncClient,
        audio_part: dict[str, Any],
        prompt: str,
    ) -> str:
        errors: list[str] = []
        rate_limited_models: list[str] = []

        total_rounds = 1 + self.transient_retries
        for round_idx in range(total_rounds):
            errors = []
            rate_limited_models = []
            had_transient = False

            for idx, model_name in enumerate(self.candidate_models):
                has_more = idx < len(self.candidate_models) - 1
                attempt_timeout = min(self.timeout_sec, 35.0) if has_more else self.timeout_sec
                try:
                    status, result_or_err = await self._generate_once(
                        client, model_name, audio_part, prompt, timeout=attempt_timeout
                    )
                except httpx.TimeoutException:
                    had_transient = True
                    errors.append(f"{model_name}: request timed out after {attempt_timeout:.0f}s")
                    continue

                if status == 200:
                    self.model = model_name
                    return result_or_err

                if status == 429:
                    rate_limited_models.append(model_name)
                    errors.append(f"{model_name}: HTTP 429 (rate limit / quota exhausted)")
                    continue

                if status == 503:
                    had_transient = True
                    errors.append(f"{model_name}: HTTP 503 ({result_or_err[:160]})")
                    continue

                if status in FALLBACK_STATUS_CODES:
                    errors.append(f"{model_name}: HTTP {status} ({result_or_err[:160]})")
                    continue

                # Non-retryable client error (e.g. 400 invalid payload, 401/403 bad API key)
                raise RuntimeError(f"Gemini API error on '{model_name}' (HTTP {status}): {result_or_err[:500]}")

            if rate_limited_models and len(rate_limited_models) == len(self.candidate_models):
                raise GeminiRateLimitError(
                    "Gemini free-tier rate limit / daily quota reached on all configured models "
                    f"({', '.join(rate_limited_models)}). "
                    "Wait ~1 minute if RPM/TPM was hit, or wait until midnight Pacific Time (PT) for daily RPD reset. "
                    "You can also adjust AUDIO_EAR_GEMINI_FALLBACK_MODELS or switch AUDIO_EAR_PROVIDER=openai_compat."
                )

            if had_transient and round_idx < total_rounds - 1:
                delay = self.transient_backoff_sec + random.uniform(0.0, 0.5)
                if delay > 0:
                    await asyncio.sleep(delay)
                continue
            break

        raise RuntimeError(
            "All candidate Gemini models failed: " + " | ".join(errors)
        )

    async def _generate_once(
        self,
        client: httpx.AsyncClient,
        model_name: str,
        audio_part: dict[str, Any],
        prompt: str,
        timeout: float | None = None,
    ) -> tuple[int, str]:
        url = f"{self.base_url}/v1beta/models/{model_name}:generateContent"
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        audio_part,
                        {"text": prompt},
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
            },
        }
        resp = await client.post(
            url,
            params={"key": self.api_key},
            json=payload,
            timeout=timeout or self.timeout_sec,
        )
        if resp.status_code >= 400:
            return resp.status_code, resp.text

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Gemini '{model_name}' returned no candidates: {data}")
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if not text.strip():
            raise RuntimeError(f"Gemini '{model_name}' returned empty text response: {data}")
        return 200, text

    async def _upload_file(
        self,
        client: httpx.AsyncClient,
        audio_path: Path,
        mime_type: str,
    ) -> tuple[str, str]:
        data = audio_path.read_bytes()
        start_url = f"{self.base_url}/upload/v1beta/files"
        init_resp = await client.post(
            start_url,
            params={"key": self.api_key},
            headers={
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(len(data)),
                "X-Goog-Upload-Header-Content-Type": mime_type,
                "Content-Type": "application/json",
            },
            json={"file": {"display_name": audio_path.name}},
        )
        init_resp.raise_for_status()
        upload_url = init_resp.headers.get("x-goog-upload-url")
        if not upload_url:
            raise RuntimeError("Gemini Files API did not return x-goog-upload-url")

        up_resp = await client.post(
            upload_url,
            headers={
                "Content-Length": str(len(data)),
                "X-Goog-Upload-Offset": "0",
                "X-Goog-Upload-Command": "upload, finalize",
            },
            content=data,
        )
        up_resp.raise_for_status()
        file_obj = up_resp.json().get("file") or {}
        return str(file_obj["name"]), str(file_obj["uri"])

    async def _delete_file(self, client: httpx.AsyncClient, file_name: str) -> None:
        try:
            await client.delete(
                f"{self.base_url}/v1beta/{file_name}",
                params={"key": self.api_key},
            )
        except Exception:
            pass
