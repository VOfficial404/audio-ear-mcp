"""Public media extractor using yt-dlp (Bilibili, YouTube, SoundCloud, podcasts, etc.)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from ..config import Settings
from ..models import AudioSourceInfo


def _download_with_ytdlp_sync(url: str, tmp_dir: Path, settings: Settings) -> tuple[Path, AudioSourceInfo]:
    import yt_dlp

    max_bytes = settings.max_download_mb * 1024 * 1024
    outtmpl = str(tmp_dir / "ytdlp_%(id)s.%(ext)s")
    ydl_opts: dict[str, Any] = {
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "max_filesize": max_bytes,
    }
    if settings.ffmpeg_bin:
        ydl_opts["ffmpeg_location"] = str(Path(settings.ffmpeg_bin).parent)

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if not info:
            raise RuntimeError(f"yt-dlp returned no info for URL: {url}")
        downloaded_path = Path(ydl.prepare_filename(info))
        if not downloaded_path.exists():
            # Fallback glob in case yt-dlp changed extension
            vid = info.get("id", "")
            candidates = list(tmp_dir.glob(f"ytdlp_{vid}.*"))
            if not candidates:
                raise FileNotFoundError(f"yt-dlp finished but output file was not found for: {url}")
            downloaded_path = candidates[0]

    source_info = AudioSourceInfo(
        original_source=url,
        platform=str(info.get("extractor_key") or info.get("extractor") or "web").lower(),
        title=info.get("track") or info.get("title"),
        artist=info.get("artist") or info.get("uploader") or info.get("channel"),
        album=info.get("album"),
        duration_sec=float(info["duration"]) if info.get("duration") else None,
        coverage="full",
        source_url=info.get("webpage_url") or url,
    )
    return downloaded_path, source_info


async def ingest_with_ytdlp(url: str, tmp_dir: Path, settings: Settings) -> tuple[Path, AudioSourceInfo]:
    return await asyncio.to_thread(_download_with_ytdlp_sync, url, tmp_dir, settings)
