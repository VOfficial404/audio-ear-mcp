"""FFmpeg / FFprobe wrapper, SILK decoding, profile-aware transcoding, and slicing."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .config import Settings

SILK_HEADERS = (b"#!SILK_V3", b"\x02#!SILK_V3")


@dataclass
class AudioProbe:
    duration_sec: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    codec: str | None = None
    title: str | None = None
    artist: str | None = None
    album: str | None = None


def resolve_binary(configured: str, default_name: str, fallback_sibling: str = "") -> str:
    if configured:
        p = Path(configured)
        if p.exists():
            return str(p)
        found = shutil.which(configured)
        if found:
            return found

    if fallback_sibling:
        sib = Path(fallback_sibling).parent / (
            f"{default_name}.exe" if Path(fallback_sibling).suffix.lower() == ".exe" else default_name
        )
        if sib.exists():
            return str(sib)

    found = shutil.which(default_name)
    if found:
        return found

    raise RuntimeError(
        f"Required binary '{default_name}' not found. Install ffmpeg or set AUDIO_EAR_{default_name.upper()}_BIN."
    )


def get_ffmpeg_bins(settings: Settings) -> tuple[str, str]:
    ffmpeg = resolve_binary(settings.ffmpeg_bin, "ffmpeg")
    ffprobe = resolve_binary(settings.ffprobe_bin, "ffprobe", fallback_sibling=ffmpeg)
    return ffmpeg, ffprobe


def is_silk_file(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            head = f.read(16)
        return any(head.startswith(sig) for sig in SILK_HEADERS)
    except OSError:
        return False


def decode_silk_to_wav(src: Path, dst_wav: Path, ffmpeg_bin: str) -> Path:
    """Decode Tencent SILK v3 (QQ/WeChat voice note) to standard WAV."""
    try:
        import pilk  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Detected Tencent SILK voice file, but 'pilk' is not installed. "
            "Install optional support via: pip install 'audio-ear-mcp[silk]'"
        ) from exc

    pcm_path = dst_wav.with_suffix(".pcm")
    try:
        pilk.decode(str(src), str(pcm_path))
        cmd = [
            ffmpeg_bin,
            "-y",
            "-f",
            "s16le",
            "-ar",
            "24000",
            "-ac",
            "1",
            "-i",
            str(pcm_path),
            str(dst_wav),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return dst_wav
    finally:
        if pcm_path.exists():
            pcm_path.unlink(missing_ok=True)


def probe_audio(path: Path, settings: Settings) -> AudioProbe:
    _, ffprobe = get_ffmpeg_bins(settings)
    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        return AudioProbe()

    data = json.loads(proc.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}

    def _to_float(v: object) -> float | None:
        try:
            return round(float(v), 3) if v is not None else None
        except (TypeError, ValueError):
            return None

    def _to_int(v: object) -> int | None:
        try:
            return int(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    return AudioProbe(
        duration_sec=_to_float(fmt.get("duration") or audio_stream.get("duration")),
        sample_rate=_to_int(audio_stream.get("sample_rate")),
        channels=_to_int(audio_stream.get("channels")),
        codec=audio_stream.get("codec_name"),
        title=tags.get("title"),
        artist=tags.get("artist") or tags.get("album_artist"),
        album=tags.get("album"),
    )


def transcode_audio(
    src: Path,
    dst_mp3: Path,
    profile: Literal["music", "speech", "ambient"],
    settings: Settings,
) -> Path:
    """Normalize audio to MP3 while preserving acoustic detail appropriate to the mode.

    - music / ambient: 44.1kHz stereo 128kbps MP3 (preserves harmonics, stereo field, timbre)
    - speech: 16kHz mono 48kbps MP3 (compact & fast while preserving vocal emotion/tone)
    """
    ffmpeg, _ = get_ffmpeg_bins(settings)
    actual_src = src
    tmp_wav: Path | None = None

    if is_silk_file(src):
        tmp_wav = dst_mp3.with_suffix(".silk.wav")
        actual_src = decode_silk_to_wav(src, tmp_wav, ffmpeg)

    dst_mp3.parent.mkdir(parents=True, exist_ok=True)
    if profile == "speech":
        audio_args = ["-ac", "1", "-ar", "16000", "-b:a", "48k"]
    else:
        audio_args = ["-ac", "2", "-ar", "44100", "-b:a", "96k"]

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(actual_src),
        "-vn",
        "-c:a",
        "libmp3lame",
        *audio_args,
        str(dst_mp3),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg transcode failed: {proc.stderr.strip()[-500:]}")
        return dst_mp3
    finally:
        if tmp_wav and tmp_wav.exists():
            tmp_wav.unlink(missing_ok=True)


def slice_audio(
    src: Path,
    dst_mp3: Path,
    start_sec: float | None,
    end_sec: float | None,
    settings: Settings,
) -> Path:
    """Precisely clip [start_sec, end_sec] from a cached audio file for focused re-listening."""
    ffmpeg, _ = get_ffmpeg_bins(settings)
    dst_mp3.parent.mkdir(parents=True, exist_ok=True)

    cmd = [ffmpeg, "-y"]
    if start_sec is not None and start_sec > 0:
        cmd += ["-ss", f"{start_sec:.3f}"]
    cmd += ["-i", str(src)]
    if end_sec is not None:
        duration = end_sec - (start_sec or 0.0)
        if duration <= 0:
            raise ValueError("end_sec must be greater than start_sec")
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vn", "-c:a", "libmp3lame", "-b:a", "128k", str(dst_mp3)]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg slice failed: {proc.stderr.strip()[-500:]}")
    return dst_mp3
