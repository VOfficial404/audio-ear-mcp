"""Unified audio ingestion router with SSRF protection and format detection."""

from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..config import Settings
from ..models import AudioSourceInfo
from .local import resolve_local_audio_path
from .netease import extract_netease_url, ingest_netease
from .ytdlp import ingest_with_ytdlp

URL_RE = re.compile(r"https?://[^\s\"'<>)\]]+", re.IGNORECASE)
DIRECT_AUDIO_EXTS = (".mp3", ".wav", ".ogg", ".opus", ".flac", ".m4a", ".aac", ".amr", ".silk")
FAKE_IP_NETWORK = ipaddress.ip_network("198.18.0.0/15")  # Common Clash/Mihomo/Sing-box TUN Fake-IP range


def extract_any_url(text: str) -> str | None:
    m = URL_RE.search(text)
    if not m:
        return None
    return m.group(0).rstrip(".,!?;:）)】》")


def validate_public_url(url: str, settings: Settings) -> None:
    """Prevent SSRF by blocking private, loopback, and link-local hosts when enabled."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    host = parsed.hostname
    if not host:
        raise ValueError(f"Invalid URL (missing hostname): {url}")

    if not settings.block_private_urls:
        return

    lowered = host.lower()
    if lowered in ("localhost", "localhost.localdomain") or lowered.endswith(".local"):
        raise PermissionError(f"Blocked private/local URL host: {host}")

    # Check literal IP first
    try:
        ip = ipaddress.ip_address(host)
        if _is_disallowed_ip(ip):
            raise PermissionError(f"Blocked private/internal IP address: {host}")
        return
    except ValueError:
        pass

    # Resolve DNS and verify all returned IPs
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror:
        return  # Let downstream HTTP client raise clean network error

    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
            # Allow public domains resolved through local TUN proxy Fake-IP DNS (198.18.0.0/15),
            # while still blocking literal 198.18.x.x URLs and all true loopback/LAN/metadata IPs.
            if isinstance(ip, ipaddress.IPv4Address) and ip in FAKE_IP_NETWORK:
                continue
            if _is_disallowed_ip(ip):
                raise PermissionError(f"Blocked URL resolving to private/internal IP ({addr}): {host}")
        except ValueError:
            continue


def _is_disallowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


async def _download_direct_http_audio(
    url: str,
    tmp_dir: Path,
    settings: Settings,
) -> tuple[Path, AudioSourceInfo]:
    validate_public_url(url, settings)
    parsed = urlparse(url)
    suffix = Path(parsed.path).suffix.lower() or ".audio"
    out_path = tmp_dir / f"direct_{abs(hash(url))}{suffix}"
    max_bytes = settings.max_download_mb * 1024 * 1024

    async with httpx.AsyncClient(follow_redirects=True, timeout=60.0) as client:
        async with client.stream("GET", url) as resp:
            resp.raise_for_status()
            validate_public_url(str(resp.url), settings)
            total = 0
            with out_path.open("wb") as f:
                async for chunk in resp.aiter_bytes(65536):
                    total += len(chunk)
                    if total > max_bytes:
                        out_path.unlink(missing_ok=True)
                        raise ValueError(f"Download exceeds max_download_mb ({settings.max_download_mb} MB)")
                    f.write(chunk)

    info = AudioSourceInfo(
        original_source=url,
        platform="http",
        title=Path(parsed.path).stem or None,
        coverage="full",
        source_url=url,
    )
    return out_path, info


async def ingest_source(
    source: str,
    tmp_dir: Path,
    settings: Settings,
) -> tuple[Path | None, AudioSourceInfo, str | None]:
    """Ingest any supported source: local file, NetEase share text/URL, direct audio URL, or yt-dlp URL."""
    stripped = source.strip()

    # 1. NetEase Cloud Music URL (including full share strings)
    if extract_netease_url(stripped):
        return await ingest_netease(stripped, tmp_dir, settings)

    # 2. Local file path (check before URL extraction in case path has unusual chars)
    maybe_path = Path(stripped).expanduser()
    if not stripped.startswith(("http://", "https://")) and maybe_path.exists():
        resolved = resolve_local_audio_path(stripped, settings)
        info = AudioSourceInfo(
            original_source=str(resolved),
            platform="local",
            title=resolved.stem,
            coverage="full",
        )
        return resolved, info, None

    # 3. Generic URL
    url = extract_any_url(stripped)
    if url:
        validate_public_url(url, settings)
        parsed_path = urlparse(url).path.lower()
        if any(parsed_path.endswith(ext) for ext in DIRECT_AUDIO_EXTS):
            path, info = await _download_direct_http_audio(url, tmp_dir, settings)
            return path, info, None
        path, info = await ingest_with_ytdlp(url, tmp_dir, settings)
        return path, info, None

    # 4. Fallback: attempt local path resolution so clean FileNotFoundError/PermissionError is raised
    resolved = resolve_local_audio_path(stripped, settings)
    info = AudioSourceInfo(
        original_source=str(resolved),
        platform="local",
        title=resolved.stem,
        coverage="full",
    )
    return resolved, info, None
