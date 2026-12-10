"""Structured data models for audio ingestion, caching, and multimodal analysis."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


AudioCoverage = Literal["full", "preview_30s", "partial", "metadata_only"]
AudioMode = Literal["auto", "music", "speech", "ambient"]
PrivacyMode = Literal["default", "local_only"]


class AudioSourceInfo(BaseModel):
    original_source: str
    platform: str = "local"
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    duration_sec: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    codec: str | None = None
    coverage: AudioCoverage = "full"
    coverage_note: str | None = None
    source_url: str | None = None


class CachedAudio(BaseModel):
    audio_id: str
    canonical_path: str
    mime_type: str
    audio_format: str  # "mp3" | "wav" | "ogg" etc.
    mode: Literal["music", "speech", "ambient"]
    source_info: AudioSourceInfo
    lyrics: str | None = None
    created_at: float


class TimelineSegment(BaseModel):
    start: str
    end: str
    summary: str


class AudioDetails(BaseModel):
    vocals_or_speakers: str = ""
    instrumentation_or_sfx: str = ""
    mood_and_tone: str = ""
    standout_moments: list[str] = Field(default_factory=list)
    sensory_imagery: str = ""


class AnalysisResult(BaseModel):
    audio_id: str
    provider: str
    model: str
    source_info: AudioSourceInfo
    overview: str
    timeline: list[TimelineSegment] = Field(default_factory=list)
    audio_details: AudioDetails = Field(default_factory=AudioDetails)
    lyrics_or_transcript: str = ""
    raw_notes: str | None = None


class DetailQueryResult(BaseModel):
    audio_id: str
    provider: str
    model: str
    question: str
    window_sec: tuple[float, float] | None = None
    coverage: AudioCoverage
    answer: str
    evidence_timestamps: list[str] = Field(default_factory=list)


class PassthroughClip(BaseModel):
    """Returned in AUDIO_EAR_PROVIDER=passthrough mode so a native-audio host listens directly."""

    audio_id: str
    file_path: str
    mime_type: str
    size_bytes: int
    window_sec: tuple[float, float] | None = None
    source_info: AudioSourceInfo
    lyrics: str | None = None
    instructions: str
    oversized: bool = False
    oversized_note: str | None = None


class AudioJobStatus(BaseModel):
    """Status record for background long-audio analysis jobs."""

    job_id: str
    status: Literal["processing", "completed", "failed"]
    audio_id: str
    source_info: AudioSourceInfo
    created_at: float
    updated_at: float
    message: str | None = None
    result: AnalysisResult | None = None
    error: str | None = None
