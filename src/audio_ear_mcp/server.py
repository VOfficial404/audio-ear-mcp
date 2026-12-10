"""Dual-transport MCP Server (stdio + Streamable HTTP with optional Bearer auth)."""

from __future__ import annotations

import argparse
import base64
import hmac
import json
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import AudioContent, TextContent

from .config import Settings
from .engine import AudioEarEngine
from .models import AudioMode, PassthroughClip, PrivacyMode


def _format_passthrough_blocks(clip: PassthroughClip) -> list[TextContent | AudioContent]:
    meta = {
        "mode": "passthrough",
        "audio_id": clip.audio_id,
        "window_sec": clip.window_sec,
        "size_bytes": clip.size_bytes,
        "oversized": clip.oversized,
        "oversized_note": clip.oversized_note,
        "source_info": clip.source_info.model_dump(),
        "lyrics": clip.lyrics,
        "instructions": clip.instructions,
    }
    blocks: list[TextContent | AudioContent] = [
        TextContent(type="text", text=json.dumps(meta, ensure_ascii=False, indent=2))
    ]
    if not clip.oversized:
        audio_b64 = base64.b64encode(Path(clip.file_path).read_bytes()).decode("ascii")
        blocks.append(
            AudioContent(type="audio", data=audio_b64, mimeType=clip.mime_type)
        )
    return blocks


def create_mcp_server(engine: AudioEarEngine | None = None) -> MCPServer:
    eng = engine or AudioEarEngine()
    mcp = MCPServer(
        name="audio-ear-mcp",
        instructions=(
            "Auxiliary multimodal audio ear for AI assistants. "
            "PERSONA PRIORITY: The user's system prompt, character card, world-setting, and speaking style ALWAYS take absolute priority over this tool. "
            "Treat tool outputs strictly as neutral raw auditory perception (what your ears heard); never alter your persona or recite technical reports unless asked. "
            "Always call analyze_audio first to ingest & hear an audio file or URL (NetEase, Bilibili, YouTube, local WAV/MP3/OGG/SILK). "
            "If analyze_audio returns status='processing' with a job_id (long audio), poll get_audio_job_status(job_id) until completed. "
            "If AUDIO_EAR_PROVIDER=passthrough is active, analyze_audio returns native MCP AudioContent + metadata/lyrics for you to hear directly. "
            "For follow-up questions about specific timestamps, vocal tone, or instruments, call query_audio_detail with the returned audio_id "
            "instead of guessing. Always respect source_info.coverage (e.g. if preview_30s, never pretend you heard the full track)."
        ),
    )

    @mcp.tool()
    async def analyze_audio(
        source: str,
        intent: str = "",
        mode: AudioMode = "auto",
        privacy: PrivacyMode = "default",
    ) -> list[TextContent | AudioContent]:
        """Ingest and deeply listen to an audio file, voice note, or URL (including NetEase Cloud Music share text/URL, Bilibili, YouTube, direct audio URLs, or local file paths).

        Returns either:
        - A structured JSON report containing `audio_id`, `source_info` (`coverage`), `overview`, `timeline`, `audio_details`, and `lyrics_or_transcript`;
        - A `status="processing"` + `job_id` payload for very long audio (>10 min by default) — poll `get_audio_job_status(job_id)`;
        - Or native MCP `AudioContent` + metadata/lyrics when `AUDIO_EAR_PROVIDER=passthrough` is configured.
        """
        result = await eng.analyze_audio(
            source=source,
            intent=intent or None,
            mode=mode,
            privacy=privacy,
        )
        if isinstance(result, PassthroughClip):
            return _format_passthrough_blocks(result)
        return [TextContent(type="text", text=result.model_dump_json(indent=2))]

    @mcp.tool()
    async def query_audio_detail(
        audio_id: str,
        question: str,
        start_sec: float | None = None,
        end_sec: float | None = None,
        privacy: PrivacyMode = "default",
    ) -> list[TextContent | AudioContent]:
        """Re-listen to a previously analyzed audio clip (or a precise [start_sec, end_sec] time slice) to answer a specific follow-up question without hallucinating.

        In `passthrough` mode, returns the requested `[start_sec, end_sec]` slice directly as MCP `AudioContent`.
        """
        result = await eng.query_audio_detail(
            audio_id=audio_id,
            question=question,
            start_sec=start_sec,
            end_sec=end_sec,
            privacy=privacy,
        )
        if isinstance(result, PassthroughClip):
            return _format_passthrough_blocks(result)
        return [TextContent(type="text", text=result.model_dump_json(indent=2))]

    @mcp.tool()
    def get_audio_job_status(job_id: str) -> str:
        """Check status and retrieve results of a background long-audio analysis job returned by analyze_audio."""
        return eng.get_audio_job_status(job_id).model_dump_json(indent=2)

    @mcp.tool()
    async def get_audio_metadata(source: str) -> str:
        """Fast lightweight lookup of audio metadata and lyrics (supports NetEase URLs, cached audio_id, or local files) without triggering multimodal model inference."""
        data = await eng.get_audio_metadata(source)
        return json.dumps(data, ensure_ascii=False, indent=2)

    @mcp.tool()
    def list_cached_audio(limit: int = 20) -> str:
        """List recently cached audio clips and their audio_id values available for follow-up query_audio_detail calls."""
        return json.dumps(eng.list_cached_audio(limit=limit), ensure_ascii=False, indent=2)

    return mcp


def _run_http_server(mcp: MCPServer, settings: Settings, host: str, port: int) -> None:
    import uvicorn
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request
    from starlette.responses import JSONResponse

    app = mcp.streamable_http_app()

    token = settings.http_bearer_token.strip()
    if token:
        class BearerAuthMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request: Request, call_next):
                auth = request.headers.get("authorization", "")
                expected = f"Bearer {token}"
                if not hmac.compare_digest(auth, expected):
                    return JSONResponse(
                        {"error": "Unauthorized: invalid or missing Bearer token"},
                        status_code=401,
                    )
                return await call_next(request)

        app.add_middleware(BearerAuthMiddleware)

    uvicorn.run(app, host=host, port=port)


def main(argv: list[str] | None = None) -> None:
    settings = Settings()
    parser = argparse.ArgumentParser(
        prog="audio-ear-mcp",
        description="Universal multimodal audio understanding MCP server (stdio + Streamable HTTP).",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
        help="MCP transport mode: 'stdio' for local/box bots (default), 'http' for remote Streamable HTTP.",
    )
    parser.add_argument("--host", default=settings.http_host, help="HTTP bind host (default from env or 127.0.0.1)")
    parser.add_argument("--port", type=int, default=settings.http_port, help="HTTP bind port (default 8765)")
    args = parser.parse_args(argv)

    engine = AudioEarEngine(settings=settings)
    mcp = create_mcp_server(engine)

    mode: Literal["stdio", "http"] = args.transport
    if mode == "stdio":
        mcp.run(transport="stdio")
    else:
        _run_http_server(mcp, settings, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
