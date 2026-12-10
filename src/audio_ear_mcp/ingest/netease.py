"""NetEase Cloud Music resolver: shortlink expansion, metadata + LRC lyrics, and full/preview fetch."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..config import Settings
from ..models import AudioCoverage, AudioSourceInfo
from .local import find_in_personal_library

NETEASE_URL_RE = re.compile(
    r"https?://(?:163cn\.tv|y\.music\.163\.com|music\.163\.com)[^\s\"'<>)\]]+",
    re.IGNORECASE,
)
SONG_ID_RE = re.compile(r"(?:[?&#]id=|/song/)(\d+)")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://music.163.com/",
}


@dataclass
class NetEaseTrack:
    song_id: str
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    duration_sec: float | None = None
    lyrics: str | None = None
    resolved_url: str | None = None


def extract_netease_url(text: str) -> str | None:
    """Extract a NetEase URL even from full share text like '分享xxx的单曲《...》https://163cn.tv/xxx'."""
    m = NETEASE_URL_RE.search(text)
    if not m:
        return None
    return m.group(0).rstrip(".,!?;:）)】》")


def extract_song_id_from_url(url: str) -> str | None:
    m = SONG_ID_RE.search(url)
    return m.group(1) if m else None


async def expand_netease_song_id(url: str, timeout: float = 15.0) -> tuple[str, str]:
    """Follow redirects on shortlinks (e.g. 163cn.tv) and return (song_id, final_url)."""
    direct_id = extract_song_id_from_url(url)
    if direct_id:
        return direct_id, url

    async with httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
        timeout=timeout,
    ) as client:
        resp = await client.get(url)
        final_url = str(resp.url)
        song_id = extract_song_id_from_url(final_url)
        if not song_id:
            # Some landing pages embed song id in HTML/canonical link
            song_id = extract_song_id_from_url(resp.text[:10000])
        if not song_id:
            raise ValueError(f"Could not extract NetEase song ID from URL: {url} (resolved: {final_url})")
        return song_id, final_url


def _build_headers(settings: Settings) -> dict[str, str]:
    headers = dict(DEFAULT_HEADERS)
    if settings.netease_cookie.strip():
        headers["Cookie"] = settings.netease_cookie.strip()
    return headers


async def fetch_netease_metadata_and_lyrics(song_id: str, settings: Settings) -> NetEaseTrack:
    """Fetch song title, artist, album, duration, and LRC lyrics."""
    headers = _build_headers(settings)
    track = NetEaseTrack(song_id=song_id, resolved_url=f"https://music.163.com/#/song?id={song_id}")

    async with httpx.AsyncClient(headers=headers, timeout=20.0) as client:
        # Prefer optional self-hosted NeteaseCloudMusicApi if configured
        api_base = settings.netease_api_base.rstrip("/")
        detail_url = (
            f"{api_base}/song/detail?ids={song_id}"
            if api_base
            else f"https://music.163.com/api/song/detail/?id={song_id}&ids=[{song_id}]"
        )
        try:
            r = await client.get(detail_url)
            if r.status_code == 200:
                payload = r.json()
                songs = payload.get("songs") or []
                if songs:
                    s = songs[0]
                    track.title = s.get("name")
                    artists = s.get("ar") or s.get("artists") or []
                    track.artist = " / ".join(a.get("name", "") for a in artists if a.get("name")) or None
                    alb = s.get("al") or s.get("album") or {}
                    track.album = alb.get("name")
                    dt_ms = s.get("dt") or s.get("duration")
                    if dt_ms:
                        track.duration_sec = round(float(dt_ms) / 1000.0, 2)
        except Exception:
            pass

        lyric_url = (
            f"{api_base}/lyric?id={song_id}"
            if api_base
            else f"https://music.163.com/api/song/lyric?id={song_id}&lv=1&tv=1"
        )
        try:
            r = await client.get(lyric_url)
            if r.status_code == 200:
                payload = r.json()
                lrc = (payload.get("lrc") or {}).get("lyric") or ""
                tlrc = (payload.get("tlyric") or {}).get("lyric") or ""
                parts = [p.strip() for p in (lrc, tlrc) if p and p.strip()]
                if parts:
                    track.lyrics = "\n\n--- Translation ---\n".join(parts) if len(parts) > 1 else parts[0]
        except Exception:
            pass

    return track


async def _resolve_netease_stream_url(
    song_id: str,
    settings: Settings,
) -> tuple[str | None, AudioCoverage, str | None]:
    """Resolve playable stream URL via user's self-hosted API or NetEase endpoint with personal cookie."""
    headers = _build_headers(settings)
    api_base = settings.netease_api_base.rstrip("/")

    async with httpx.AsyncClient(headers=headers, timeout=20.0) as client:
        # 1) User-hosted NeteaseCloudMusicApi (most reliable for full VIP tracks with user cookie)
        if api_base:
            params: dict[str, str] = {"id": song_id, "level": "exhigh"}
            if settings.netease_cookie.strip():
                params["cookie"] = settings.netease_cookie.strip()
            r = await client.get(f"{api_base}/song/url/v1", params=params)
            if r.status_code == 200:
                data = (r.json().get("data") or [None])[0]
                if data and data.get("url"):
                    is_trial = bool(data.get("freeTrialInfo"))
                    cov: AudioCoverage = "preview_30s" if is_trial else "full"
                    note = "NetEase returned a free trial preview clip." if is_trial else None
                    return str(data["url"]), cov, note

        # 2) Direct NetEase enhancer endpoint (works for free tracks, or full tracks if cookie grants access)
        r = await client.post(
            "https://music.163.com/api/song/enhance/player/url",
            data={"ids": f"[{song_id}]", "br": "320000"},
        )
        if r.status_code == 200:
            data = (r.json().get("data") or [None])[0]
            if data and data.get("url"):
                is_trial = bool(data.get("freeTrialInfo"))
                cov = "preview_30s" if is_trial else "full"
                note = "NetEase returned a 30s preview clip (VIP/region restriction)." if is_trial else None
                return str(data["url"]), cov, note

        # 3) Public outer mp3 fallback (free tracks only)
        outer_url = f"https://music.163.com/song/media/outer/url?id={song_id}.mp3"
        head = await client.get(outer_url, follow_redirects=True)
        ct = head.headers.get("content-type", "").lower()
        if head.status_code == 200 and ("audio/" in ct or "octet-stream" in ct) and len(head.content) > 32768:
            return str(head.url), "full", None

    return None, "metadata_only", (
        "Could not fetch playable audio stream from NetEase (likely VIP/copyright restricted). "
        "Configure AUDIO_EAR_NETEASE_COOKIE, AUDIO_EAR_NETEASE_API_BASE, or AUDIO_EAR_MUSIC_LIBRARY_DIRS."
    )


async def ingest_netease(
    raw_source: str,
    tmp_dir: Path,
    settings: Settings,
) -> tuple[Path | None, AudioSourceInfo, str | None]:
    """Resolve and fetch a NetEase Cloud Music track plus metadata & lyrics."""
    url = extract_netease_url(raw_source)
    if not url:
        raise ValueError(f"No NetEase URL found in: {raw_source}")

    song_id, final_url = await expand_netease_song_id(url)
    track = await fetch_netease_metadata_and_lyrics(song_id, settings)

    base_info = AudioSourceInfo(
        original_source=raw_source,
        platform="netease",
        title=track.title,
        artist=track.artist,
        album=track.album,
        duration_sec=track.duration_sec,
        source_url=final_url,
    )

    # Priority 1: Personal local music library (lossless / full track, zero risk)
    local_hit = find_in_personal_library(track.title, track.artist, settings)
    if local_hit is not None:
        base_info.coverage = "full"
        base_info.coverage_note = f"Matched full track from personal music library: {local_hit.name}"
        return local_hit, base_info, track.lyrics

    # Priority 2: Stream URL from self-hosted API or NetEase with user cookie
    stream_url, coverage, note = await _resolve_netease_stream_url(song_id, settings)
    base_info.coverage = coverage
    base_info.coverage_note = note
    if not stream_url:
        return None, base_info, track.lyrics

    max_bytes = settings.max_download_mb * 1024 * 1024
    out_path = tmp_dir / f"netease_{song_id}.mp3"
    async with httpx.AsyncClient(headers=_build_headers(settings), follow_redirects=True, timeout=60.0) as client:
        async with client.stream("GET", stream_url) as resp:
            resp.raise_for_status()
            total = 0
            with out_path.open("wb") as f:
                async for chunk in resp.aiter_bytes(65536):
                    total += len(chunk)
                    if total > max_bytes:
                        out_path.unlink(missing_ok=True)
                        raise ValueError(f"Audio exceeds max_download_mb ({settings.max_download_mb} MB)")
                    f.write(chunk)

    return out_path, base_info, track.lyrics
