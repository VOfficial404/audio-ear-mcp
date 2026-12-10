"""Hybrid provider router supporting cloud APIs and strict local_only privacy mode."""

from __future__ import annotations

from ..config import Settings
from ..models import PrivacyMode
from .base import AudioProvider
from .gemini import GeminiAudioProvider
from .openai_compat import OpenAICompatAudioProvider


def select_provider(settings: Settings, privacy: PrivacyMode = "default") -> AudioProvider:
    if privacy == "local_only":
        if not settings.local_base_url:
            raise RuntimeError(
                "privacy='local_only' was requested, but AUDIO_EAR_LOCAL_BASE_URL is not configured. "
                "Refusing to send private audio to a cloud API."
            )
        return OpenAICompatAudioProvider(
            api_key=settings.local_api_key,
            base_url=settings.local_base_url,
            model=settings.local_model,
            provider_name="local_openai_compat",
            timeout_sec=settings.request_timeout_sec,
        )

    if settings.provider == "gemini":
        if settings.gemini_api_key:
            return GeminiAudioProvider(
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                base_url=settings.gemini_base_url,
                fallback_models=settings.parsed_gemini_fallback_models(),
                timeout_sec=settings.request_timeout_sec,
                transient_retries=settings.gemini_503_retries,
                transient_backoff_sec=settings.gemini_503_backoff_sec,
            )
        # Graceful fallback if user configured openai_api_key without changing AUDIO_EAR_PROVIDER
        if settings.openai_api_key:
            return OpenAICompatAudioProvider(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                model=settings.openai_model,
                provider_name="openai_compat",
                stream=settings.openai_stream,
                data_uri=settings.openai_data_uri,
                timeout_sec=settings.request_timeout_sec,
            )
        raise RuntimeError(
            "No cloud audio API key configured. Set AUDIO_EAR_GEMINI_API_KEY "
            "or AUDIO_EAR_OPENAI_API_KEY (or use privacy='local_only' with AUDIO_EAR_LOCAL_BASE_URL)."
        )

    return OpenAICompatAudioProvider(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        model=settings.openai_model,
        provider_name="openai_compat",
        stream=settings.openai_stream,
        data_uri=settings.openai_data_uri,
        timeout_sec=settings.request_timeout_sec,
    )
