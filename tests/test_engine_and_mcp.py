"""End-to-end engine, two-stage re-listening, privacy routing, and MCP tool registration tests."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from mcp.types import AudioContent, TextContent

from audio_ear_mcp.config import Settings
from audio_ear_mcp.engine import AudioEarEngine
from audio_ear_mcp.models import AudioJobStatus, PassthroughClip
from audio_ear_mcp.providers.base import AudioProvider
from audio_ear_mcp.providers.gemini import GeminiAudioProvider, GeminiRateLimitError
from audio_ear_mcp.providers.registry import select_provider
from audio_ear_mcp.server import create_mcp_server

FIXTURES = Path(__file__).parent / "fixtures"
FFMPEG_DEFAULT = Path(r"D:\Claude code\.tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe")


class FakeAudioProvider(AudioProvider):
    name = "fake"
    model = "fake-omni-1"

    def __init__(self) -> None:
        self.calls: list[tuple[Path, str]] = []

    async def listen(self, audio_path: Path, mime_type: str, audio_format: str, prompt: str) -> str:
        self.calls.append((audio_path, prompt))
        if "follow-up question" in prompt:
            return json.dumps(
                {
                    "answer": "Between 1.0s and 3.5s, the harmony moves from C major to A minor then F major.",
                    "evidence_timestamps": ["00:01", "00:02"],
                }
            )
        return json.dumps(
            {
                "overview": "Five synthetic warm chords progressing C-Am-F-G-C with no vocals.",
                "timeline": [
                    {"start": "00:00", "end": "00:03", "summary": "C major into A minor"},
                    {"start": "00:03", "end": "00:06", "summary": "F major, G major, resolving to high C"},
                ],
                "audio_details": {
                    "vocals_or_speakers": "None (instrumental only)",
                    "instrumentation_or_sfx": "Warm electric-piano-like synthesized chords",
                    "mood_and_tone": "Calm, clean, gently nostalgic",
                },
                "lyrics_or_transcript": "",
            }
        )


async def test_two_stage_analyze_and_slice_relisten(tmp_path: Path) -> None:
    fake = FakeAudioProvider()
    s = Settings(
        cache_dir=tmp_path / "cache",
        ffmpeg_bin=str(FFMPEG_DEFAULT) if FFMPEG_DEFAULT.exists() else "",
    )
    engine = AudioEarEngine(settings=s, provider_factory=lambda _s, _p: fake)

    wav = FIXTURES / "test_02_pure_music_chords.wav"
    res = await engine.analyze_audio(str(wav), intent="分析一下和弦和氛围")
    assert res.audio_id.startswith("aud_")
    assert res.source_info.coverage == "full"
    assert "C-Am-F-G-C" in res.overview
    assert len(res.timeline) == 2

    # Cached list should contain our clip
    listed = engine.list_cached_audio()
    assert len(listed) == 1
    assert listed[0]["audio_id"] == res.audio_id

    # Follow-up sliced re-listening
    detail = await engine.query_audio_detail(
        audio_id=res.audio_id,
        question="1到3.5秒的和弦怎么走的？",
        start_sec=1.0,
        end_sec=3.5,
    )
    assert detail.window_sec == (1.0, 3.5)
    assert "A minor" in detail.answer
    assert len(fake.calls) == 2
    # Second call should have listened to the sliced file, smaller than original canonical mp3
    assert fake.calls[1][0].stat().st_size < fake.calls[0][0].stat().st_size


def test_local_only_privacy_refuses_cloud_leak() -> None:
    s = Settings(gemini_api_key="cloud-secret-key", local_base_url="")
    with pytest.raises(RuntimeError, match="local_only"):
        select_provider(s, privacy="local_only")

    s_local = Settings(gemini_api_key="cloud-secret-key", local_base_url="http://127.0.0.1:8000/v1")
    prov = select_provider(s_local, privacy="local_only")
    assert prov.name == "local_openai_compat"


async def test_mcp_server_tools_wired(tmp_path: Path) -> None:
    fake = FakeAudioProvider()
    s = Settings(
        cache_dir=tmp_path / "cache",
        ffmpeg_bin=str(FFMPEG_DEFAULT) if FFMPEG_DEFAULT.exists() else "",
    )
    engine = AudioEarEngine(settings=s, provider_factory=lambda _s, _p: fake)
    mcp = create_mcp_server(engine)
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {
        "analyze_audio",
        "query_audio_detail",
        "get_audio_job_status",
        "get_audio_metadata",
        "list_cached_audio",
    }
    # Also verify Streamable HTTP app builds cleanly
    app = mcp.streamable_http_app()
    assert app is not None


async def test_gemini_429_fallback_switches_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prov = GeminiAudioProvider(
        api_key="test-key",
        model="gemini-primary",
        fallback_models=["gemini-backup"],
    )
    tried: list[str] = []

    async def fake_once(_self, _client, model_name, _audio_part, _prompt, timeout=None):
        tried.append(model_name)
        if model_name == "gemini-primary":
            return 429, "RESOURCE_EXHAUSTED"
        return 200, '{"overview": "ok"}'

    monkeypatch.setattr(GeminiAudioProvider, "_generate_once", fake_once)
    sample = tmp_path / "a.mp3"
    sample.write_bytes(b"ID3test")
    text = await prov.listen(sample, "audio/mpeg", "mp3", "describe")
    assert text == '{"overview": "ok"}'
    assert tried == ["gemini-primary", "gemini-backup"]
    assert prov.model == "gemini-backup"


async def test_gemini_all_429_raises_actionable_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prov = GeminiAudioProvider(
        api_key="test-key",
        model="gemini-primary",
        fallback_models=["gemini-backup"],
    )

    async def always_429(_self, _client, _model_name, _audio_part, _prompt, timeout=None):
        return 429, "RESOURCE_EXHAUSTED"

    monkeypatch.setattr(GeminiAudioProvider, "_generate_once", always_429)
    sample = tmp_path / "a.mp3"
    sample.write_bytes(b"ID3test")
    with pytest.raises(GeminiRateLimitError, match="midnight Pacific Time"):
        await prov.listen(sample, "audio/mpeg", "mp3", "describe")


async def test_gemini_503_transient_retry_recovers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prov = GeminiAudioProvider(
        api_key="test-key",
        model="gemini-primary",
        fallback_models=["gemini-backup"],
        transient_retries=1,
        transient_backoff_sec=0.0,
    )
    calls: list[str] = []

    async def flaky_503(_self, _client, model_name, _audio_part, _prompt, timeout=None):
        calls.append(model_name)
        # First round both models 503; second round primary recovers
        if len(calls) <= 2:
            return 503, "high demand"
        return 200, '{"overview": "recovered"}'

    monkeypatch.setattr(GeminiAudioProvider, "_generate_once", flaky_503)
    sample = tmp_path / "a.mp3"
    sample.write_bytes(b"ID3test")
    text = await prov.listen(sample, "audio/mpeg", "mp3", "describe")
    assert text == '{"overview": "recovered"}'
    assert calls == ["gemini-primary", "gemini-backup", "gemini-primary"]


async def test_passthrough_returns_mcp_audio_content_and_slice(tmp_path: Path) -> None:
    s = Settings(
        provider="passthrough",
        cache_dir=tmp_path / "cache",
        ffmpeg_bin=str(FFMPEG_DEFAULT) if FFMPEG_DEFAULT.exists() else "",
    )
    engine = AudioEarEngine(settings=s)
    mcp = create_mcp_server(engine)

    wav = FIXTURES / "test_02_pure_music_chords.wav"
    res = await mcp.call_tool("analyze_audio", {"source": str(wav), "intent": "听和弦"})
    blocks = list(res.content)
    assert any(isinstance(b, TextContent) for b in blocks)
    audio_blocks = [b for b in blocks if isinstance(b, AudioContent)]
    assert len(audio_blocks) == 1
    assert audio_blocks[0].mime_type == "audio/mpeg"
    assert len(audio_blocks[0].data) > 100

    meta = json.loads([b for b in blocks if isinstance(b, TextContent)][0].text)
    assert meta["mode"] == "passthrough"
    assert meta["oversized"] is False
    audio_id = meta["audio_id"]

    # Sliced passthrough via query_audio_detail
    slice_res = await mcp.call_tool(
        "query_audio_detail",
        {"audio_id": audio_id, "question": "听1到3秒", "start_sec": 1.0, "end_sec": 3.0},
    )
    slice_blocks = list(slice_res.content)
    slice_audio = [b for b in slice_blocks if isinstance(b, AudioContent)]
    assert len(slice_audio) == 1
    assert len(slice_audio[0].data) < len(audio_blocks[0].data)


async def test_passthrough_oversized_guard_omits_audio_blob(tmp_path: Path) -> None:
    s = Settings(
        provider="passthrough",
        passthrough_max_mb=0.001,  # 1 KB cap triggers guard
        cache_dir=tmp_path / "cache",
        ffmpeg_bin=str(FFMPEG_DEFAULT) if FFMPEG_DEFAULT.exists() else "",
    )
    engine = AudioEarEngine(settings=s)
    clip = await engine.analyze_audio(str(FIXTURES / "test_02_pure_music_chords.wav"))
    assert isinstance(clip, PassthroughClip)
    assert clip.oversized is True
    assert "AUDIO_EAR_PASSTHROUGH_MAX_MB" in (clip.oversized_note or "")


async def test_long_audio_triggers_async_job_and_completes(tmp_path: Path) -> None:
    fake = FakeAudioProvider()
    s = Settings(
        async_threshold_sec=2.0,  # Force 6.5s fixture to take async path
        cache_dir=tmp_path / "cache",
        ffmpeg_bin=str(FFMPEG_DEFAULT) if FFMPEG_DEFAULT.exists() else "",
    )
    engine = AudioEarEngine(settings=s, provider_factory=lambda _s, _p: fake)
    job = await engine.analyze_audio(str(FIXTURES / "test_02_pure_music_chords.wav"))
    assert isinstance(job, AudioJobStatus)
    assert job.status == "processing"
    assert job.job_id.startswith("job_")

    done = await engine.jobs.wait_for(job.job_id)
    assert done.status == "completed"
    assert done.result is not None
    assert "C-Am-F-G-C" in done.result.overview
    assert engine.get_audio_job_status(job.job_id).status == "completed"
