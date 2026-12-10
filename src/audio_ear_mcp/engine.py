"""High-level AudioEarEngine orchestrating ingest, transcode, caching, passthrough, and async jobs."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Literal

from .audio_ops import probe_audio, slice_audio, transcode_audio
from .cache import AudioCache
from .config import Settings
from .ingest.netease import (
    expand_netease_song_id,
    extract_netease_url,
    fetch_netease_metadata_and_lyrics,
)
from .ingest.router import ingest_source
from .jobs import AudioJobManager
from .models import (
    AnalysisResult,
    AudioDetails,
    AudioJobStatus,
    AudioMode,
    AudioSourceInfo,
    CachedAudio,
    DetailQueryResult,
    PassthroughClip,
    PrivacyMode,
    TimelineSegment,
)
from .providers.base import (
    AudioProvider,
    build_analysis_prompt,
    build_detail_query_prompt,
    parse_json_object,
)
from .providers.registry import select_provider


class AudioEarEngine:
    def __init__(
        self,
        settings: Settings | None = None,
        provider_factory: Callable[[Settings, PrivacyMode], AudioProvider] | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.cache = AudioCache(self.settings)
        self.jobs = AudioJobManager(self.settings)
        self._provider_factory = provider_factory or select_provider

    def _resolve_profile(
        self,
        mode: AudioMode,
        source_info: AudioSourceInfo,
    ) -> Literal["music", "speech", "ambient"]:
        if mode != "auto":
            return mode
        if source_info.platform in ("netease", "qqmusic", "spotify", "soundcloud", "music"):
            return "music"
        return "music"

    def _build_passthrough_clip(
        self,
        entry: CachedAudio,
        file_path: Path,
        instructions: str,
        window_sec: tuple[float, float] | None = None,
    ) -> PassthroughClip:
        size = file_path.stat().st_size
        max_bytes = int(self.settings.passthrough_max_mb * 1024 * 1024)
        oversized = max_bytes > 0 and size > max_bytes
        oversized_note = None
        if oversized:
            oversized_note = (
                f"Clip size ({size / 1024 / 1024:.2f} MB) exceeds AUDIO_EAR_PASSTHROUGH_MAX_MB "
                f"({self.settings.passthrough_max_mb:.1f} MB). Call query_audio_detail with audio_id='{entry.audio_id}' "
                "and start_sec/end_sec to fetch a smaller slice."
            )
        return PassthroughClip(
            audio_id=entry.audio_id,
            file_path=str(file_path),
            mime_type=entry.mime_type,
            size_bytes=size,
            window_sec=window_sec,
            source_info=entry.source_info,
            lyrics=entry.lyrics,
            instructions=instructions,
            oversized=oversized,
            oversized_note=oversized_note,
        )

    async def prepare_audio(
        self,
        source: str,
        mode: AudioMode = "auto",
    ) -> CachedAudio | tuple[None, AudioSourceInfo, str | None]:
        """Ingest, normalize, probe, and cache an audio source (or reuse an existing audio_id)."""
        stripped = source.strip()
        if stripped.startswith("aud_"):
            existing = self.cache.get(stripped)
            if existing is None:
                raise KeyError(f"Cached audio_id not found or expired: {stripped}")
            return existing

        raw_path, source_info, lyrics = await ingest_source(stripped, self.cache.tmp_dir, self.settings)
        if raw_path is None:
            return None, source_info, lyrics

        profile = self._resolve_profile(mode, source_info)
        expected_duration = source_info.duration_sec

        orig_probe = probe_audio(raw_path, self.settings)
        if not source_info.title and orig_probe.title:
            source_info.title = orig_probe.title
        if not source_info.artist and orig_probe.artist:
            source_info.artist = orig_probe.artist
        if not source_info.album and orig_probe.album:
            source_info.album = orig_probe.album

        audio_id = self.cache.compute_audio_id(raw_path, salt=f"{profile}:{source_info.platform}")
        cached = self.cache.get(audio_id)
        if cached is not None:
            return cached

        canonical_mp3 = self.cache.media_dir / f"{audio_id}.mp3"
        transcode_audio(raw_path, canonical_mp3, profile=profile, settings=self.settings)

        try:
            raw_path.resolve().relative_to(self.cache.tmp_dir.resolve())
            raw_path.unlink(missing_ok=True)
        except ValueError:
            pass

        final_probe = probe_audio(canonical_mp3, self.settings)
        source_info.duration_sec = final_probe.duration_sec or orig_probe.duration_sec or expected_duration
        source_info.sample_rate = final_probe.sample_rate
        source_info.channels = final_probe.channels
        source_info.codec = final_probe.codec or "mp3"

        if (
            expected_duration
            and source_info.duration_sec
            and source_info.coverage == "full"
            and source_info.duration_sec <= 35.0
            and expected_duration >= 60.0
            and source_info.duration_sec < expected_duration * 0.5
        ):
            source_info.coverage = "preview_30s"
            source_info.coverage_note = (
                f"Downloaded clip is only {source_info.duration_sec:.1f}s out of {expected_duration:.1f}s "
                "(likely VIP/copyright preview)."
            )

        entry = CachedAudio(
            audio_id=audio_id,
            canonical_path=str(canonical_mp3),
            mime_type="audio/mpeg",
            audio_format="mp3",
            mode=profile,
            source_info=source_info,
            lyrics=lyrics,
            created_at=time.time(),
        )
        return self.cache.save(entry)

    async def _run_model_analysis(
        self,
        prepared: CachedAudio,
        intent: str | None,
        privacy: PrivacyMode,
    ) -> AnalysisResult:
        provider = self._provider_factory(self.settings, privacy)
        prompt = build_analysis_prompt(
            source_info=prepared.source_info,
            mode=prepared.mode,
            intent=intent,
            lyrics=prepared.lyrics,
        )
        raw_reply = await provider.listen(
            audio_path=Path(prepared.canonical_path),
            mime_type=prepared.mime_type,
            audio_format=prepared.audio_format,
            prompt=prompt,
        )
        parsed = parse_json_object(raw_reply)
        if not parsed:
            return AnalysisResult(
                audio_id=prepared.audio_id,
                provider=provider.name,
                model=provider.model,
                source_info=prepared.source_info,
                overview=raw_reply.strip(),
                lyrics_or_transcript=prepared.lyrics or "",
                raw_notes="Model response was not strict JSON; returned raw text in overview.",
            )

        timeline: list[TimelineSegment] = []
        for item in parsed.get("timeline") or []:
            if isinstance(item, dict):
                timeline.append(
                    TimelineSegment(
                        start=str(item.get("start", "00:00")),
                        end=str(item.get("end", "")),
                        summary=str(item.get("summary", "")),
                    )
                )

        raw_details = parsed.get("audio_details") or {}
        raw_moments = raw_details.get("standout_moments") or []
        if isinstance(raw_moments, str):
            standout = [raw_moments] if raw_moments.strip() else []
        else:
            standout = [str(m).strip() for m in raw_moments if str(m).strip()]
        details = AudioDetails(
            vocals_or_speakers=str(raw_details.get("vocals_or_speakers", "")),
            instrumentation_or_sfx=str(raw_details.get("instrumentation_or_sfx", "")),
            mood_and_tone=str(raw_details.get("mood_and_tone", "")),
            standout_moments=standout,
            sensory_imagery=str(raw_details.get("sensory_imagery", "")),
        )

        return AnalysisResult(
            audio_id=prepared.audio_id,
            provider=provider.name,
            model=provider.model,
            source_info=prepared.source_info,
            overview=str(parsed.get("overview", "")).strip(),
            timeline=timeline,
            audio_details=details,
            lyrics_or_transcript=str(parsed.get("lyrics_or_transcript", "") or prepared.lyrics or ""),
        )

    async def analyze_audio(
        self,
        source: str,
        intent: str | None = None,
        mode: AudioMode = "auto",
        privacy: PrivacyMode = "default",
    ) -> AnalysisResult | PassthroughClip | AudioJobStatus:
        prepared = await self.prepare_audio(source=source, mode=mode)
        if isinstance(prepared, tuple):
            _, source_info, lyrics = prepared
            return AnalysisResult(
                audio_id="",
                provider="none",
                model="none",
                source_info=source_info,
                overview=(
                    "Audio stream could not be retrieved (metadata/lyrics only). "
                    + (source_info.coverage_note or "")
                ).strip(),
                lyrics_or_transcript=lyrics or "",
            )

        # Passthrough mode: hand native MCP AudioContent + metadata/lyrics directly to the host LLM
        if self.settings.provider == "passthrough" and privacy != "local_only":
            hint = (
                "Passthrough mode active: the normalized audio clip is attached as MCP AudioContent. "
                "Listen to it directly with your built-in audio capability, respect source_info.coverage, "
                f"and call query_audio_detail(audio_id='{prepared.audio_id}', question=..., start_sec=..., end_sec=...) "
                "if you need a zoomed-in slice."
            )
            if intent:
                hint += f" User intent: {intent}"
            return self._build_passthrough_clip(prepared, Path(prepared.canonical_path), instructions=hint)

        # Long-audio async guard: avoid host MCP call timeouts (30-60s) on podcasts/long recordings
        threshold = self.settings.async_threshold_sec
        duration = prepared.source_info.duration_sec or 0.0
        if threshold > 0 and duration > threshold:
            return self.jobs.submit(
                audio_id=prepared.audio_id,
                source_info=prepared.source_info,
                runner=lambda: self._run_model_analysis(prepared, intent=intent, privacy=privacy),
            )

        return await self._run_model_analysis(prepared, intent=intent, privacy=privacy)

    def get_audio_job_status(self, job_id: str) -> AudioJobStatus:
        return self.jobs.get(job_id)

    async def query_audio_detail(
        self,
        audio_id: str,
        question: str,
        start_sec: float | None = None,
        end_sec: float | None = None,
        privacy: PrivacyMode = "default",
    ) -> DetailQueryResult | PassthroughClip:
        entry = self.cache.get(audio_id)
        if entry is None:
            raise KeyError(
                f"audio_id '{audio_id}' not found in cache (may have expired). "
                "Call analyze_audio again with the original source."
            )

        target_path = Path(entry.canonical_path)
        window: tuple[float, float] | None = None
        if start_sec is not None or end_sec is not None:
            s0 = max(0.0, float(start_sec or 0.0))
            s1 = float(end_sec) if end_sec is not None else (entry.source_info.duration_sec or s0 + 30.0)
            if s1 <= s0:
                raise ValueError(f"Invalid slice window: start_sec ({s0}) must be < end_sec ({s1}).")
            slice_name = f"{audio_id}_{int(s0 * 1000)}_{int(s1 * 1000)}.mp3"
            slice_path = self.cache.slices_dir / slice_name
            if not slice_path.exists():
                slice_audio(target_path, slice_path, start_sec=s0, end_sec=s1, settings=self.settings)
            target_path = slice_path
            window = (s0, s1)

        if self.settings.provider == "passthrough" and privacy != "local_only":
            window_desc = f"[{window[0]:.1f}s - {window[1]:.1f}s]" if window else "full cached clip"
            hint = (
                f"Passthrough detail slice ({window_desc}) attached as MCP AudioContent. "
                f"Listen directly and answer: {question}"
            )
            return self._build_passthrough_clip(entry, target_path, instructions=hint, window_sec=window)

        provider = self._provider_factory(self.settings, privacy)
        prompt = build_detail_query_prompt(
            question=question,
            source_info=entry.source_info,
            window_sec=window,
            lyrics=entry.lyrics,
        )
        raw_reply = await provider.listen(
            audio_path=target_path,
            mime_type="audio/mpeg",
            audio_format="mp3",
            prompt=prompt,
        )
        parsed = parse_json_object(raw_reply)
        if not parsed:
            return DetailQueryResult(
                audio_id=audio_id,
                provider=provider.name,
                model=provider.model,
                question=question,
                window_sec=window,
                coverage=entry.source_info.coverage,
                answer=raw_reply.strip(),
            )

        return DetailQueryResult(
            audio_id=audio_id,
            provider=provider.name,
            model=provider.model,
            question=question,
            window_sec=window,
            coverage=entry.source_info.coverage,
            answer=str(parsed.get("answer", "")).strip(),
            evidence_timestamps=[str(t) for t in (parsed.get("evidence_timestamps") or [])],
        )

    async def get_audio_metadata(self, source: str) -> dict[str, object]:
        """Fast lightweight lookup of metadata & lyrics without running multimodal inference."""
        stripped = source.strip()
        if stripped.startswith("aud_"):
            cached = self.cache.get(stripped)
            if not cached:
                raise KeyError(f"Cached audio_id not found: {stripped}")
            return {
                "audio_id": cached.audio_id,
                "source_info": cached.source_info.model_dump(),
                "lyrics": cached.lyrics,
            }

        netease_url = extract_netease_url(stripped)
        if netease_url:
            song_id, final_url = await expand_netease_song_id(netease_url)
            track = await fetch_netease_metadata_and_lyrics(song_id, self.settings)
            return {
                "platform": "netease",
                "song_id": song_id,
                "url": final_url,
                "title": track.title,
                "artist": track.artist,
                "album": track.album,
                "duration_sec": track.duration_sec,
                "lyrics": track.lyrics,
            }

        local_path = Path(stripped).expanduser()
        if local_path.exists() and local_path.is_file():
            probe = probe_audio(local_path, self.settings)
            return {
                "platform": "local",
                "path": str(local_path.resolve()),
                "title": probe.title or local_path.stem,
                "artist": probe.artist,
                "album": probe.album,
                "duration_sec": probe.duration_sec,
                "sample_rate": probe.sample_rate,
                "channels": probe.channels,
                "codec": probe.codec,
            }

        raise ValueError(
            "get_audio_metadata currently supports cached audio_id, NetEase URLs, or local files. "
            "Use analyze_audio for generic media URLs."
        )

    def list_cached_audio(self, limit: int = 20) -> list[dict[str, object]]:
        entries = self.cache.list_entries(limit=limit)
        return [
            {
                "audio_id": e.audio_id,
                "title": e.source_info.title,
                "artist": e.source_info.artist,
                "platform": e.source_info.platform,
                "duration_sec": e.source_info.duration_sec,
                "coverage": e.source_info.coverage,
                "mode": e.mode,
                "created_at": e.created_at,
            }
            for e in entries
        ]
