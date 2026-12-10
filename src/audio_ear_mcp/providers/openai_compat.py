"""OpenAI-compatible multimodal audio provider (DashScope Qwen-Omni, OpenAI gpt-audio, OpenRouter, local vLLM)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import httpx

from .base import AudioProvider


class OpenAICompatAudioProvider(AudioProvider):
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        provider_name: str = "openai_compat",
        stream: bool = False,
        data_uri: bool = False,
        timeout_sec: float = 90.0,
    ) -> None:
        if not base_url:
            raise ValueError(f"Base URL is required for provider '{provider_name}'.")
        self.name = provider_name
        self.api_key = api_key or "no-key"
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.stream = stream
        self.data_uri = data_uri
        self.timeout_sec = timeout_sec

    async def listen(
        self,
        audio_path: Path,
        mime_type: str,
        audio_format: str,
        prompt: str,
    ) -> str:
        raw_b64 = base64.b64encode(audio_path.read_bytes()).decode("ascii")
        audio_data = f"data:{mime_type};base64,{raw_b64}" if self.data_uri else raw_b64

        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": audio_data,
                                "format": audio_format,
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        }
        if self.stream:
            payload["stream"] = True

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"

        async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
            if not self.stream:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code >= 400:
                    raise RuntimeError(
                        f"{self.name} API error {resp.status_code}: {resp.text[:500]}"
                    )
                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise RuntimeError(f"{self.name} returned no choices: {data}")
                msg = choices[0].get("message") or {}
                content = msg.get("content")
                if isinstance(content, list):
                    content = "".join(
                        p.get("text", "") for p in content if isinstance(p, dict)
                    )
                if not content or not str(content).strip():
                    raise RuntimeError(f"{self.name} returned empty content: {data}")
                return str(content)

            # Streaming SSE assembly (useful for endpoints like legacy DashScope qwen-omni-turbo)
            chunks: list[str] = []
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    raise RuntimeError(
                        f"{self.name} streaming API error {resp.status_code}: {body.decode('utf-8', 'ignore')[:500]}"
                    )
                async for line in resp.aiter_lines():
                    line = line.strip()
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        continue
                    try:
                        event = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    delta = ((event.get("choices") or [{}])[0].get("delta")) or {}
                    piece = delta.get("content")
                    if piece:
                        chunks.append(str(piece))
            text = "".join(chunks)
            if not text.strip():
                raise RuntimeError(f"{self.name} stream completed with empty content.")
            return text
