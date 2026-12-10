"""Configuration for audio-ear-mcp via environment variables (.env supported)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUDIO_EAR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Primary provider
    provider: Literal["gemini", "openai_compat", "passthrough"] = "gemini"

    # Gemini provider
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"
    gemini_fallback_models: str = "gemini-3-flash-preview,gemini-3.5-flash-lite,gemini-flash-latest,gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    gemini_503_retries: int = 1
    gemini_503_backoff_sec: float = 1.5

    # OpenAI-compatible provider (DashScope Qwen-Omni, OpenAI gpt-audio, OpenRouter, etc.)
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-audio-1.5"
    openai_stream: bool = False
    openai_data_uri: bool = False

    # Local/private OpenAI-compatible provider (used when privacy="local_only")
    local_base_url: str = ""
    local_api_key: str = "local-no-key"
    local_model: str = "Qwen2.5-Omni-7B"

    # Music platform & personal library
    netease_cookie: str = ""
    netease_api_base: str = ""
    music_library_dirs: str = ""

    # Media tools & cache
    ffmpeg_bin: str = ""
    ffprobe_bin: str = ""
    cache_dir: Path = Field(default_factory=lambda: Path.cwd() / ".audio-ear-cache")
    cache_ttl_hours: float = 24.0
    max_download_mb: int = 120
    passthrough_max_mb: float = 12.0
    async_threshold_sec: float = 600.0
    request_timeout_sec: float = 90.0

    # Security & HTTP server
    allowed_media_dirs: str = ""
    http_bearer_token: str = ""
    http_host: str = "127.0.0.1"
    http_port: int = 8765
    block_private_urls: bool = True

    def parsed_allowed_media_dirs(self) -> list[Path]:
        return [
            Path(p.strip()).expanduser().resolve()
            for p in self.allowed_media_dirs.split(",")
            if p.strip()
        ]

    def parsed_music_library_dirs(self) -> list[Path]:
        return [
            Path(p.strip()).expanduser().resolve()
            for p in self.music_library_dirs.split(",")
            if p.strip()
        ]

    def parsed_gemini_fallback_models(self) -> list[str]:
        out: list[str] = []
        for m in self.gemini_fallback_models.split(","):
            name = m.strip()
            if name and name != self.gemini_model and name not in out:
                out.append(name)
        return out
