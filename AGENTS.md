# AGENTS.md — AI Maintainer Handbook for `audio-ear-mcp`

This repository (`D:\AICode\audio-ear-mcp`) is **fully owned and maintained by AI agents**. Every agent picking up this project must read this file before making changes.

---

## 1. Mission & Design Philosophy

`audio-ear-mcp` is a **universal, open-source, dual-transport MCP Server (`stdio` + `Streamable HTTP`) and Agent Skill (`SKILL.md`)** that gives any AI assistant (Muse / Grok Bot, AstrBot, Claude Desktop, Cursor, OpenClaw, Antigravity, etc.) genuine **deep multimodal audio understanding** — speech, vocal emotion/tone, music melody/instrumentation/arrangement, ambient sound effects, speaker diarization, and timestamped follow-up re-listening.

### Core Architectural Invariants (DO NOT BREAK)
1. **One Core, Dual Shell**:
   - All business logic lives in `src/audio_ear_mcp/` (`AudioEarEngine`).
   - Transport shell supports both `--transport stdio` (local / Linux-Box bots reading materialized attachments directly) and `--transport http` (remote Streamable HTTP + Docker + Bearer auth).
   - `SKILL.md` stays in sync with MCP tool names, parameters, and anti-hallucination rules.
2. **Anti-Hallucination Two-Stage Listening**:
   - Stage 1 (`analyze_audio`) ingests, normalizes, caches by SHA256 (`audio_id`), and returns a structured global report.
   - Stage 2 (`query_audio_detail`) slices `[start_sec, end_sec]` via `ffmpeg` and re-listens to answer follow-up questions accurately instead of letting the host LLM guess.
3. **Honest Coverage Reporting**:
   - Never claim `coverage="full"` when a track is a 30s preview or metadata-only. Preserve the duration-mismatch guard in `engine.py`.
4. **Strict Privacy & Security Boundaries**:
   - `privacy="local_only"` MUST NEVER silently fall back to a cloud API. Raise immediately if `AUDIO_EAR_LOCAL_BASE_URL` is unset.
   - Keep `block_private_urls=True` (SSRF protection) and `allowed_media_dirs` path enforcement intact.
   - Never log, print, or commit `.env`, API keys, or `AUDIO_EAR_NETEASE_COOKIE`.
5. **MCP Python SDK v2**:
   - Uses `mcp>=2.0.0` (`from mcp.server.mcpserver import MCPServer`). Do NOT revert to deprecated `mcp.server.fastmcp.FastMCP`.

---

## 2. Local Windows Dev Environment Rules (CRITICAL: NO `C:` WRITES)

The user explicitly requires **keeping all tools, caches, virtual environments, temp files, and repo files on `D:` — never write project artifacts or caches to `C:`**.

### Pre-installed Tool Paths on This Machine
- Repo root: `D:\AICode\audio-ear-mcp`
- `uv` / `uvx`: `D:\Claude code\.tools\uv\uv.exe`
- `uv` cache: `D:\Claude code\.tools\uv\cache`
- Python 3.12.16: `D:\Claude code\.tools\uv\python\cpython-3.12.16-windows-x86_64-none\python.exe`
- `ffmpeg` / `ffprobe`: `D:\Claude code\.tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe`
- Project virtualenv: `D:\AICode\audio-ear-mcp\.venv`

### Standard PowerShell Commands (Windows PowerShell 5.1 — NO `&&`)

**Sync dependencies:**
```powershell
$repo = "D:\AICode\audio-ear-mcp"
$env:UV_CACHE_DIR = "D:\Claude code\.tools\uv\cache"
$env:UV_PYTHON_INSTALL_DIR = "D:\Claude code\.tools\uv\python"
$env:UV_PYTHON = "D:\Claude code\.tools\uv\python\cpython-3.12.16-windows-x86_64-none\python.exe"
$env:TEMP = Join-Path $repo ".tmp"
$env:TMP = Join-Path $repo ".tmp"
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
Set-Location $repo
& "D:\Claude code\.tools\uv\uv.exe" sync --extra dev
Remove-Item -Recurse -Force $env:TEMP -ErrorAction SilentlyContinue
```

**Run unit test suite:**
```powershell
$repo = "D:\AICode\audio-ear-mcp"
$env:TEMP = Join-Path $repo ".tmp"
$env:TMP = Join-Path $repo ".tmp"
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
Set-Location $repo
& "D:\AICode\audio-ear-mcp\.venv\Scripts\pytest.exe" -v
$code = $LASTEXITCODE
Remove-Item -Recurse -Force $env:TEMP -ErrorAction SilentlyContinue
exit $code
```

**Run live smoke test (requires `.env` with valid API key):**
```powershell
$repo = "D:\AICode\audio-ear-mcp"
$env:TEMP = Join-Path $repo ".tmp"
$env:TMP = Join-Path $repo ".tmp"
$env:PYTHONIOENCODING = "utf-8"
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
Set-Location $repo
& "D:\AICode\audio-ear-mcp\.venv\Scripts\python.exe" -u "scripts\smoke_test.py"
Remove-Item -Recurse -Force $env:TEMP -ErrorAction SilentlyContinue
```

---

## 3. Repository Structure & Module Map

```text
D:\AICode\audio-ear-mcp\
├── AGENTS.md                   # This file (primary AI maintainer instructions)
├── CLAUDE.md                   # Compatibility pointer to AGENTS.md & HANDOFF.md
├── HANDOFF.md                  # Current verified status, host bot findings, and prioritized backlog
├── README.md                   # Public open-source documentation (English)
├── README.zh-CN.md             # Simplified Chinese documentation (keep in sync with README.md)
├── BOT_SETUP.md                # Interactive self-setup playbook for AI Bots to read & execute
├── SKILL.md                    # Bundled universal Agent Skill for LLM clients
├── Dockerfile                  # Remote Streamable HTTP container (includes ffmpeg)
├── LICENSE                     # MIT
├── pyproject.toml              # Package metadata, dependencies, `audio-ear-mcp` CLI entry point
├── .env.example                # Safe configuration template (never commit `.env`)
├── scripts/
│   └── smoke_test.py           # Live end-to-end verification script (local WAV + NetEase + slice)
├── src/audio_ear_mcp/
│   ├── config.py               # Pydantic Settings (`AUDIO_EAR_*` env vars)
│   ├── models.py               # Pydantic schemas (AudioSourceInfo, CachedAudio, AnalysisResult, DetailQueryResult)
│   ├── audio_ops.py            # ffprobe, ffmpeg transcode (music 44.1kHz 96k stereo / speech 16kHz 48k mono), SILK v3 (`pilk`), slicing
│   ├── cache.py                # Content-addressed SHA256 cache (`aud_<16hex>`) with TTL cleanup
│   ├── jobs.py                 # Background async job manager (`job_<12hex>`) for long audio (>10 min)
│   ├── engine.py               # Core orchestration (`analyze_audio`, `query_audio_detail`, `get_audio_job_status`, `get_audio_metadata`, `list_cached_audio`)
│   ├── server.py               # MCPServer (v2) tool registration + `AudioContent` passthrough + `stdio` / `http` + Bearer auth middleware
│   ├── ingest/
│   │   ├── router.py           # Unified source router + SSRF validator (`validate_public_url`) + direct HTTP download
│   │   ├── local.py            # Path allowlist enforcement + personal music library lossless matcher
│   │   ├── netease.py          # Share-text URL extraction, shortlink expansion (`163cn.tv`), metadata + LRC lyrics, full/preview stream fetch
│   │   └── ytdlp.py            # Bilibili / YouTube / SoundCloud / podcast extraction via `yt-dlp`
│   └── providers/
│       ├── base.py             # `AudioProvider` ABC, structured prompt builders, resilient JSON parser
│       ├── gemini.py           # Google Gemini REST provider (inline <=18MB, Files API >18MB, 404/429/503/timeout fallback chain)
│       ├── openai_compat.py    # OpenAI `input_audio` provider (DashScope Qwen-Omni, OpenAI `gpt-audio`, OpenRouter, local vLLM/SGLang; SSE stream support)
│       └── registry.py         # Hybrid router (`default` cloud vs strict `local_only`)
└── tests/
    ├── fixtures/               # Synthetic diagnostic WAVs (speech+melody+beeps, pure chords)
    ├── test_audio_ops.py
    ├── test_netease_and_ingest.py
    └── test_engine_and_mcp.py
```

---

## 4. Hard-Won Live Provider & Platform Notes (Verified 2026-12)

1. **Gemini Free-Tier Model Reality**:
   - `gemini-2.5-flash`, `gemini-2.5-flash-lite`, and `gemini-4-argon` return `404` for new AI Studio free-tier accounts.
   - Live-verified free-tier audio models: **`gemini-3-flash-preview`** and **`gemini-3.5-flash-lite`**.
   - Do **not** set `generationConfig.responseMimeType = "application/json"` for Gemini 3 thinking models (observed to stall latency significantly on full-song audio). Rely on `parse_json_object()` in `providers/base.py`.
   - Google AI Studio free tier experiences intermittent peak-hour `503 (high demand)` spikes; always preserve the `404/429/503/TimeoutException` fallback chain in `providers/gemini.py`.
2. **Audio + Lyrics Fusion**:
   - Do NOT ask the model to echo full LRC lyrics back into JSON when reference lyrics are already cached — keep `lyrics_or_transcript` concise so full-song analysis finishes in ~6–15s rather than timing out.
3. **Target Closed Bot Baseline** (see `HANDOFF.md` for full diagnostics):
   - Host bot materializes user file attachments inside its Linux container at `/home/box/agent-data/agents/<id>/attachments/<sha256>.<ext>` and supports `uvx` `stdio` MCP + outbound HTTPS.

---

## 5. Maintainer Checklist Before Completing Any Task

- [ ] Run full `pytest -v` (all tests must pass with zero warnings).
- [ ] Verify CLI entry point (`audio-ear-mcp --help`) still works.
- [ ] If any MCP tool signature, env var, or behavior changed, update `README.md`, `README.zh-CN.md`, `BOT_SETUP.md`, `.env.example`, `SKILL.md`, and `HANDOFF.md`.
- [ ] Confirm `.env` and `.audio-ear-cache/` remain gitignored and never contain committed secrets.
- [ ] Clean up temporary `.tmp/` directories and ensure zero writes touched `C:`.
