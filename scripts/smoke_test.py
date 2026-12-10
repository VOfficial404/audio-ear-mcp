"""Live smoke test runner for audio-ear-mcp using your configured .env API key."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from audio_ear_mcp.config import Settings
from audio_ear_mcp.engine import AudioEarEngine

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FFMPEG = Path(r"D:\Claude code\.tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe")


async def run_smoke(source: str, intent: str, follow_up: str | None, start_sec: float | None, end_sec: float | None) -> None:
    settings = Settings()
    if not settings.ffmpeg_bin and DEFAULT_FFMPEG.exists():
        settings.ffmpeg_bin = str(DEFAULT_FFMPEG)

    engine = AudioEarEngine(settings=settings)
    print(f"=== [1/2] analyze_audio: {source} ===")
    res = await engine.analyze_audio(source=source, intent=intent)
    print(json.dumps(res.model_dump(), ensure_ascii=False, indent=2))

    if follow_up and res.audio_id:
        print(f"\n=== [2/2] query_audio_detail ({res.audio_id}) window=({start_sec}, {end_sec}) ===")
        detail = await engine.query_audio_detail(
            audio_id=res.audio_id,
            question=follow_up,
            start_sec=start_sec,
            end_sec=end_sec,
        )
        print(json.dumps(detail.model_dump(), ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a live listening test against audio-ear-mcp.")
    parser.add_argument(
        "source",
        nargs="?",
        default=str(REPO_ROOT / "tests" / "fixtures" / "test_01_speech_and_tones.wav"),
        help="Local audio path, NetEase URL/share text, or Bilibili/YouTube URL (defaults to test_01_speech_and_tones.wav)",
    )
    parser.add_argument(
        "--intent",
        default="请完整描述听到的语音内容（含暗号）、说话人情绪音色，以及人声前后的音乐或音效细节。",
        help="Listening focus passed to analyze_audio",
    )
    parser.add_argument("--follow-up", default="开头0到2秒的旋律是什么音色和走向？结尾有没有提示音，一共响了几声？")
    parser.add_argument("--start", type=float, default=None)
    parser.add_argument("--end", type=float, default=None)
    args = parser.parse_args()

    asyncio.run(run_smoke(args.source, args.intent, args.follow_up, args.start, args.end))


if __name__ == "__main__":
    main()
