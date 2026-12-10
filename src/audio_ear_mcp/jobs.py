"""Background async job manager for long-audio analysis (prevents host MCP timeouts)."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

from .config import Settings
from .models import AnalysisResult, AudioJobStatus, AudioSourceInfo


class AudioJobManager:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.jobs_dir = settings.cache_dir.expanduser().resolve() / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def _job_path(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def _write(self, record: AudioJobStatus) -> None:
        self._job_path(record.job_id).write_text(
            record.model_dump_json(indent=2),
            encoding="utf-8",
        )

    def submit(
        self,
        audio_id: str,
        source_info: AudioSourceInfo,
        runner: Callable[[], Awaitable[AnalysisResult]],
    ) -> AudioJobStatus:
        self.cleanup_expired()
        now = time.time()
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        record = AudioJobStatus(
            job_id=job_id,
            status="processing",
            audio_id=audio_id,
            source_info=source_info,
            created_at=now,
            updated_at=now,
            message=(
                f"Audio duration ({source_info.duration_sec:.1f}s) exceeds async threshold "
                f"({self.settings.async_threshold_sec:.0f}s). Running analysis in background; "
                f"poll get_audio_job_status(job_id='{job_id}') shortly."
                if source_info.duration_sec is not None
                else f"Running analysis in background; poll get_audio_job_status(job_id='{job_id}')."
            ),
        )
        self._write(record)

        async def _execute() -> None:
            try:
                res = await runner()
                done = record.model_copy(
                    update={
                        "status": "completed",
                        "updated_at": time.time(),
                        "message": "Audio analysis completed.",
                        "result": res,
                        "error": None,
                    }
                )
                self._write(done)
            except Exception as exc:
                failed = record.model_copy(
                    update={
                        "status": "failed",
                        "updated_at": time.time(),
                        "message": "Background audio analysis failed.",
                        "error": str(exc),
                    }
                )
                self._write(failed)
            finally:
                self._tasks.pop(job_id, None)

        self._tasks[job_id] = asyncio.create_task(_execute())
        return record

    def get(self, job_id: str) -> AudioJobStatus:
        path = self._job_path(job_id)
        if not path.exists():
            raise KeyError(f"job_id '{job_id}' not found (invalid or expired).")
        return AudioJobStatus.model_validate_json(path.read_text(encoding="utf-8"))

    async def wait_for(self, job_id: str) -> AudioJobStatus:
        """Await an active background task (primarily useful in tests)."""
        task = self._tasks.get(job_id)
        if task is not None:
            await task
        return self.get(job_id)

    def cleanup_expired(self) -> int:
        ttl_sec = self.settings.cache_ttl_hours * 3600.0
        if ttl_sec <= 0:
            return 0
        now = time.time()
        removed = 0
        for p in list(self.jobs_dir.glob("job_*.json")):
            if p.stem in self._tasks:
                continue
            try:
                rec = AudioJobStatus.model_validate_json(p.read_text(encoding="utf-8"))
                if (now - rec.updated_at) > ttl_sec:
                    p.unlink(missing_ok=True)
                    removed += 1
            except Exception:
                continue
        return removed
