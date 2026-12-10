"""Content-addressed local audio cache with TTL eviction for multi-turn re-listening."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .config import Settings
from .models import CachedAudio


class AudioCache:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.root = settings.cache_dir.expanduser().resolve()
        self.media_dir = self.root / "media"
        self.meta_dir = self.root / "meta"
        self.slices_dir = self.root / "slices"
        self.tmp_dir = self.root / "tmp"
        for d in (self.media_dir, self.meta_dir, self.slices_dir, self.tmp_dir):
            d.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def compute_audio_id(file_path: Path, salt: str = "") -> str:
        h = hashlib.sha256()
        if salt:
            h.update(salt.encode("utf-8"))
        with file_path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return f"aud_{h.hexdigest()[:16]}"

    def _meta_path(self, audio_id: str) -> Path:
        return self.meta_dir / f"{audio_id}.json"

    def save(self, entry: CachedAudio) -> CachedAudio:
        self.cleanup_expired()
        self._meta_path(entry.audio_id).write_text(
            entry.model_dump_json(indent=2),
            encoding="utf-8",
        )
        return entry

    def get(self, audio_id: str) -> CachedAudio | None:
        meta_path = self._meta_path(audio_id)
        if not meta_path.exists():
            return None
        try:
            entry = CachedAudio.model_validate_json(meta_path.read_text(encoding="utf-8"))
        except Exception:
            return None

        ttl_sec = self.settings.cache_ttl_hours * 3600.0
        if ttl_sec > 0 and (time.time() - entry.created_at) > ttl_sec:
            self.delete(audio_id)
            return None
        if not Path(entry.canonical_path).exists():
            return None
        return entry

    def list_entries(self, limit: int = 20) -> list[CachedAudio]:
        self.cleanup_expired()
        items: list[CachedAudio] = []
        for meta_path in self.meta_dir.glob("aud_*.json"):
            try:
                entry = CachedAudio.model_validate_json(meta_path.read_text(encoding="utf-8"))
                if Path(entry.canonical_path).exists():
                    items.append(entry)
            except Exception:
                continue
        items.sort(key=lambda x: x.created_at, reverse=True)
        return items[:limit]

    def delete(self, audio_id: str) -> None:
        meta_path = self._meta_path(audio_id)
        if meta_path.exists():
            try:
                data = json.loads(meta_path.read_text(encoding="utf-8"))
                canonical = data.get("canonical_path")
                if canonical and Path(canonical).exists():
                    Path(canonical).unlink(missing_ok=True)
            except Exception:
                pass
            meta_path.unlink(missing_ok=True)
        for slice_file in self.slices_dir.glob(f"{audio_id}_*"):
            slice_file.unlink(missing_ok=True)

    def cleanup_expired(self) -> int:
        ttl_sec = self.settings.cache_ttl_hours * 3600.0
        if ttl_sec <= 0:
            return 0
        now = time.time()
        removed = 0
        for meta_path in list(self.meta_dir.glob("aud_*.json")):
            try:
                data = json.loads(meta_path.read_text(encoding="utf-8"))
                if (now - float(data.get("created_at", 0))) > ttl_sec:
                    self.delete(meta_path.stem)
                    removed += 1
            except Exception:
                continue
        return removed
