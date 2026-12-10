"""Real ffmpeg/ffprobe tests for probing, dual-profile transcoding, and precise slicing."""

from __future__ import annotations

from pathlib import Path
import pytest

from audio_ear_mcp.audio_ops import is_silk_file, probe_audio, slice_audio, transcode_audio
from audio_ear_mcp.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"
FFMPEG_DEFAULT = Path(r"D:\Claude code\.tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe")


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        cache_dir=tmp_path / "cache",
        ffmpeg_bin=str(FFMPEG_DEFAULT) if FFMPEG_DEFAULT.exists() else "",
    )


def test_probe_fixture_wavs(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    wav1 = FIXTURES / "test_01_speech_and_tones.wav"
    wav2 = FIXTURES / "test_02_pure_music_chords.wav"
    assert wav1.exists() and wav2.exists()

    p2 = probe_audio(wav2, s)
    assert p2.duration_sec is not None and 6.4 <= p2.duration_sec <= 6.6
    assert p2.sample_rate == 22050
    assert p2.channels == 1
    assert not is_silk_file(wav2)


def test_transcode_music_and_speech_profiles(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    src = FIXTURES / "test_01_speech_and_tones.wav"

    music_mp3 = transcode_audio(src, tmp_path / "music.mp3", profile="music", settings=s)
    speech_mp3 = transcode_audio(src, tmp_path / "speech.mp3", profile="speech", settings=s)

    pm = probe_audio(music_mp3, s)
    ps = probe_audio(speech_mp3, s)

    assert pm.sample_rate == 44100
    assert pm.channels == 2
    assert ps.sample_rate == 16000
    assert ps.channels == 1
    assert speech_mp3.stat().st_size < music_mp3.stat().st_size


def test_slice_audio_window(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    src = FIXTURES / "test_02_pure_music_chords.wav"
    sliced = slice_audio(src, tmp_path / "slice.mp3", start_sec=1.0, end_sec=3.5, settings=s)
    p = probe_audio(sliced, s)
    assert p.duration_sec is not None
    assert 2.3 <= p.duration_sec <= 2.7


def test_detect_silk_header(tmp_path: Path) -> None:
    fake_silk = tmp_path / "voice.silk"
    fake_silk.write_bytes(b"\x02#!SILK_V3abcdef")
    assert is_silk_file(fake_silk)
