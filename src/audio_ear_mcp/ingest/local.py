"""Safe local audio loader and optional personal music library matcher."""

from __future__ import annotations

import re
from pathlib import Path

from ..config import Settings

AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".amr", ".silk", ".webm", ".mp4"}


def resolve_local_audio_path(raw_path: str, settings: Settings) -> Path:
    path = Path(raw_path).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {raw_path}")

    allowed = settings.parsed_allowed_media_dirs()
    if allowed:
        if not any(_is_within(path, root) for root in allowed):
            raise PermissionError(
                f"Access denied: '{path}' is outside AUDIO_EAR_ALLOWED_MEDIA_DIRS."
            )
    return path


def _is_within(target: Path, root: Path) -> bool:
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False


def _normalize_token(text: str) -> str:
    return re.sub(r"[\s\-_()（）【】\[\]《》'\".,!?:：·/\\]+", "", text.lower())


def find_in_personal_library(
    title: str | None,
    artist: str | None,
    settings: Settings,
) -> Path | None:
    """Search user-configured local music library directories for a lossless/full track match."""
    if not title:
        return None
    dirs = settings.parsed_music_library_dirs()
    if not dirs:
        return None

    norm_title = _normalize_token(title)
    norm_artist = _normalize_token(artist or "")
    if not norm_title:
        return None

    best_match: tuple[int, Path] | None = None
    ext_rank = {".flac": 3, ".wav": 3, ".m4a": 2, ".mp3": 2, ".ogg": 1, ".opus": 1}

    for root in dirs:
        if not root.exists():
            continue
        for candidate in root.rglob("*"):
            if not candidate.is_file():
                continue
            ext = candidate.suffix.lower()
            if ext not in AUDIO_EXTENSIONS:
                continue
            haystack = _normalize_token(f"{candidate.parent.name} {candidate.stem}")
            if norm_title not in haystack:
                continue
            score = 10 + ext_rank.get(ext, 0)
            if norm_artist and norm_artist in haystack:
                score += 10
            if best_match is None or score > best_match[0]:
                best_match = (score, candidate)

    return best_match[1] if best_match else None
