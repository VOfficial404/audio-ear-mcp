# audio-ear-mcp

[![CI](https://github.com/VOfficial404/audio-ear-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/VOfficial404/audio-ear-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

**English** | [简体中文](./README.zh-CN.md) | [🤖 Auto-Setup Guide for AI Bots (BOT_SETUP.md)](./BOT_SETUP.md)

Universal **dual-transport MCP Server (`stdio` + `Streamable HTTP`) & Agent Skill** that gives any AI assistant (Muse / Grok Bot, AstrBot, Claude Desktop, Cursor, OpenClaw, etc.) genuine **deep multimodal audio understanding** — speech, emotion/tone, music melody & arrangement, ambient sound effects, speaker diarization, and timestamped follow-up re-listening.

---

## Fastest Setup: Let Your Bot Install Itself!

If your AI assistant can read web pages and configure MCP (e.g., Muse / Grok Bot, OpenClaw, Claude Code), simply paste this message to your Bot:

> Please read `https://raw.githubusercontent.com/VOfficial404/audio-ear-mcp/main/BOT_SETUP.md` and follow its steps to check my environment and set up `audio-ear-mcp` for me.

Your Bot will check `ffmpeg`/`uvx`, ask which provider you prefer (including free Gemini AI Studio or zero-key passthrough), register the MCP server safely, and run a self-check.

## Why?

Most chat bots and coding agents either cannot hear audio at all, or only run pure Speech-to-Text (Whisper), which hallucinates on music and discards vocal tone, emotion, instruments, and ambient sound.

`audio-ear-mcp` acts as a pluggable **"multimodal ear"**:
- **Zero host plugins needed**: Works over standard MCP (`stdio` for local/sandboxed bots that materialize attachments to disk, or `Streamable HTTP` for remote/cloud bots).
- **Anti-hallucination two-stage listening**:
  1. `analyze_audio`: Ingests, normalizes, caches (`audio_id`), and returns a rich structured listening report (plus honest `coverage: full | preview_30s | metadata_only`).
  2. `query_audio_detail`: Re-listens to a cached clip or precise `[start_sec, end_sec]` slice on follow-up questions instead of letting the main LLM guess.
- **Multi-source ingestion**: Local files (WAV/MP3/OGG/FLAC/M4A + optional Tencent SILK v3 decoding for QQ/WeChat voice notes), NetEase Cloud Music share texts & shortlinks (`163cn.tv` / `music.163.com` with metadata + LRC lyrics fusion + personal library / cookie support), Bilibili / YouTube / podcasts via `yt-dlp`, and direct HTTP audio URLs (with SSRF protection).
- **Hybrid model router**: Pluggable **Gemini**, **Alibaba DashScope Qwen-Omni**, **OpenAI Audio**, **OpenRouter / One-API**, and strict **`local_only`** private model routing (e.g. local vLLM/SGLang running `Qwen2.5-Omni-7B`).

---

## Supported Audio Models (Examples)

| Backend | `AUDIO_EAR_PROVIDER` | Example Models | Best For |
| :--- | :--- | :--- | :--- |
| **Google Gemini** *(Recommended)* | `gemini` | `gemini-4-hydrogen` *(free)*, `gemini-3-flash-preview`, `gemini-3.5-flash-lite`, `gemini-4-neon` / `gemini-4-carbon` *(paid)* | Best overall music, instrumentation, SFX, emotion, multi-speaker & long audio; free tier at AI Studio with auto-fallback |
| **Alibaba DashScope (Qwen-Omni)** | `openai_compat` | `qwen3.8-omni-flash`, `qwen3.5-omni-plus`, `qwen-omni-turbo` | China direct access, strong Chinese speech/dialect & lyric nuance |
| **OpenAI Audio** | `openai_compat` | `gpt-audio-1.5`, `gpt-audio`, `gpt-4o-audio-preview` | Standard OpenAI ecosystem, conversational tone/emotion |
| **OpenRouter / One-API / New-API** | `openai_compat` | Any audio-capable model exposed via `input_audio` | Single gateway key to switch models |
| **Host Built-in Audio (Zero API Key)** | `passthrough` | Host's own native audio model | Zero external API key: returns native MCP `AudioContent` + lyrics/metadata directly to audio-capable hosts |
| **Local Private (vLLM / SGLang)** | `privacy="local_only"` | `Qwen2.5-Omni-7B`, `Qwen3-Omni` | Sensitive recordings that must never leave your machine |

---

## Quick Start

### Prerequisites
- Python 3.11+ (or `uv` / `uvx`)
- `ffmpeg` & `ffprobe` in `PATH` (or configured via `AUDIO_EAR_FFMPEG_BIN`)

### Mode A: Local / Bot Linux Box (`stdio`, Recommended)

Ideal for bots that materialize user attachments inside a local directory or Linux sandbox (e.g. `/home/box/.../attachments/*.wav`), AstrBot, Claude Desktop, Cursor, etc.

```json
{
  "mcpServers": {
    "audio-ear": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/VOfficial404/audio-ear-mcp", "audio-ear-mcp"],
      "env": {
        "AUDIO_EAR_PROVIDER": "gemini",
        "AUDIO_EAR_GEMINI_API_KEY": "YOUR_FREE_AI_STUDIO_KEY",
        "AUDIO_EAR_GEMINI_MODEL": "gemini-4-hydrogen",
        "AUDIO_EAR_NETEASE_COOKIE": "MUSIC_U=optional_personal_cookie"
      }
    }
  }
}
```

> **Zero external API key?** If your host bot already has a native audio model and supports MCP `AudioContent`, simply set `"AUDIO_EAR_PROVIDER": "passthrough"` and omit any API key.

> Using DashScope Qwen-Omni instead? Set:
> - `AUDIO_EAR_PROVIDER=openai_compat`
> - `AUDIO_EAR_OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`
> - `AUDIO_EAR_OPENAI_API_KEY=sk-...`
> - `AUDIO_EAR_OPENAI_MODEL=qwen3.8-omni-flash`

### Mode B: Remote Shared Server (`Streamable HTTP` + Docker)

Ideal for cloud-hosted bots without local shell access, or sharing one private instance across multiple bots while keeping personal cookies/local music libraries isolated on your own server.

```bash
docker build -t audio-ear-mcp .
docker run -d --name audio-ear-mcp \
  -p 8765:8765 \
  -e AUDIO_EAR_PROVIDER=gemini \
  -e AUDIO_EAR_GEMINI_API_KEY=YOUR_KEY \
  -e AUDIO_EAR_HTTP_BEARER_TOKEN=replace-with-strong-secret \
  -v $(pwd)/cache:/data/cache \
  audio-ear-mcp
```

Connect your Bot to `https://your-domain/mcp` with header `Authorization: Bearer replace-with-strong-secret`.

---

## MCP Tools

| Tool | Purpose |
| :--- | :--- |
| `analyze_audio(source, intent?, mode?, privacy?)` | Ingests audio (path / URL / NetEase share text), caches it (`audio_id`), and returns structured deep listening analysis (or `job_id` if >10 min, or MCP `AudioContent` in `passthrough` mode) |
| `query_audio_detail(audio_id, question, start_sec?, end_sec?, privacy?)` | Re-listens to the cached audio or an exact `[start_sec, end_sec]` slice for follow-up questions (or returns the sliced `AudioContent` in `passthrough` mode) |
| `get_audio_job_status(job_id)` | Polls status and fetches results for long-audio background analysis jobs |
| `get_audio_metadata(source)` | Fast metadata & LRC lyrics lookup without running multimodal inference |
| `list_cached_audio(limit?)` | Lists cached `audio_id` items available for follow-up queries |

## Bundled Agent Skill

Copy `SKILL.md` into your agent's skills directory (or system instructions) so the host LLM consistently uses two-stage re-listening and respects `coverage` tags without hallucinating.

## Optional: QQ / WeChat SILK Voice Decoding

Install the optional `silk` extra when handling `.silk` / `.amr` QQ or WeChat voice notes:

```bash
pip install ".[silk]"
```

## Privacy & Responsible Use

- Personal platform cookies (`AUDIO_EAR_NETEASE_COOKIE`) are intended strictly for private, self-hosted personal use. Never expose an authenticated instance publicly without `AUDIO_EAR_HTTP_BEARER_TOKEN`.
- SSRF protection (`AUDIO_EAR_BLOCK_PRIVATE_URLS=true`) is enabled by default.
- Set `AUDIO_EAR_ALLOWED_MEDIA_DIRS` on shared machines to restrict local filesystem reads.
