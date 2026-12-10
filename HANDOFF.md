# HANDOFF.md — Project Status, Live Verification & Roadmap

**Last Updated**: 2026-12-10  
**Repository**: `D:\AICode\audio-ear-mcp`  
**Ownership**: Fully AI-maintained open-source project (`audio-ear-mcp` v0.1.0)

---

## 1. Current Verified Status (Phase 1 MVP Complete)

Everything in Phase 1 MVP is implemented and verified on Windows (`D:` drive, Python 3.12.16, `mcp==2.3.0`, `ffmpeg` GPL build):

### Automated Tests (`17/17 passed` in ~1.4s)
- `tests/test_audio_ops.py`: Real `ffprobe`, dual-profile `ffmpeg` MP3 transcoding (`music` 44.1kHz stereo 96k vs `speech` 16kHz mono 48k), precise `[start_sec, end_sec]` slicing, Tencent SILK v3 header detection.
- `tests/test_netease_and_ingest.py`: Full NetEase share-text URL extraction (`163cn.tv`), song ID parsing, SSRF blocking (loopback/RFC1918/link-local/ftp), `allowed_media_dirs` enforcement, personal music library lossless priority matching.
- `tests/test_engine_and_mcp.py`: End-to-end two-stage `analyze_audio` + sliced `query_audio_detail`, strict `local_only` cloud-leak refusal, MCP v2 `MCPServer` tool registration (5 tools) & `streamable_http_app()` build, Gemini `429` model fallback, transient `503` backoff retry recovery, MCP `AudioContent` passthrough (full + sliced + oversized guard), and long-audio background async job lifecycle (`get_audio_job_status`).

### Live End-to-End Verification (Real Free-Tier Google AI Studio Key)
1. **Diagnostic Speech + Tones Fixture (`tests/fixtures/test_01_speech_and_tones.wav`)**:
   - `analyze_audio` (`gemini-3.5-flash-lite` via auto-fallback): Correctly identified young female Chinese voice, calm formal test tone, spoken passphrase ("蓝鲸四二" / "兰京42"), and electronic intro/outro tones.
   - `query_audio_detail` (`gemini-3-flash-preview`): Accurately described the 0–2s synthetic bell/electric-piano arpeggio AND counted **exactly 3 outro beeps** at `00:11`.
2. **Real NetEase Cloud Music Share Text (`https://163cn.tv/bmULqH3j`, 《わらわを俗世へ連れてって！》)**:
   - Expanded `163cn.tv` shortlink → fetched full metadata + bilingual JP/CN timestamped LRC lyrics + **full 252.0s (4m12s) audio stream (`coverage="full"`)** without needing a cookie on this free track.
   - Full-track `analyze_audio` + 25s sliced `query_audio_detail` (`190s–215s`, `03:10–03:35`) completed in **29s total**: accurately captured genre fusion (EDM + traditional Japanese instrumentation + gong SFX + live crowd calls), the 6-part timeline, and the exact emotional pivot at `03:16` from chaotic comedy to trembling vulnerability into the `03:28` vocal climax.
   - Direct full-track emotion query (`query_audio_detail` on full track) completed in **<10s** with evidence timestamps `00:11, 00:21, 01:46, 03:16, 03:28`.

---

## 2. Target Host Bot Baseline (From Phase 0 Diagnostics)

The user's primary closed/hosted Linux-Box bot (Muse/Grok-style assistant) was empirically probed and graded **Tier A+**:
- **Attachments**: User-attached audio files are materialized directly on the bot's Linux box at:
  `/home/box/agent-data/agents/<agent-id>/attachments/<sha256>.<ext>`
- **NetEase Share Links**: Delivered verbatim as plain text + `https://163cn.tv/...` URL (not stripped into unreadable cards).
- **Native Audio Capability**: **None** (bot previously fell back to local Whisper — which hallucinated `"字幕by索兰娅"` on pure chords — plus Python FFT).
- **Extensibility**: Supports local `stdio` MCP (`uvx` / `npx`), remote HTTPS MCP (with auth headers / OAuth), Linux `bash`, outbound HTTPS, and `127.0.0.1` ports.
- **Unverified Minor Item**: Mobile chat voice notes (as opposed to uploaded `.wav` attachments) have not yet been checked to confirm whether they land in the exact same `/home/box/.../attachments/` path.

---

## 3. Known Caveats & Operational Notes

1. **Gemini Free-Tier Peak-Hour `503` Spikes**:
   - Even with a 7-model fallback chain, Google AI Studio free tier occasionally returns `503 high demand` across multiple models during peak evening hours (China time ~22:30–23:15).
   - Mitigation options: short retry-with-backoff on `503` (see P1 backlog) or switching `AUDIO_EAR_PROVIDER=openai_compat` to Alibaba DashScope (`qwen3.8-omni-flash`).
2. **NetEase VIP / DRM Tracks**:
   - Free tracks work out-of-the-box; VIP/copyright-restricted tracks require configuring `AUDIO_EAR_NETEASE_COOKIE`, `AUDIO_EAR_NETEASE_API_BASE` (self-hosted NeteaseCloudMusicApi), or `AUDIO_EAR_MUSIC_LIBRARY_DIRS` (local FLAC/MP3 folder). Otherwise `coverage` honestly degrades to `preview_30s` or `metadata_only`.
3. **QQ / WeChat SILK Voice Notes**:
   - Decoding requires optional extra `pip install ".[silk]"` (`pilk`). Not installed by default to keep base installs lightweight on all OSes.
4. **Local `.env` Present**:
   - The user created `D:\AICode\audio-ear-mcp\.env` with their personal Gemini API key for local testing. It is gitignored in `.gitignore` — NEVER stage or commit it when initializing git.

---

## 4. Prioritized Backlog (Ready for Autonomous AI Execution)

### P0 — Open-Source Release Readiness (COMPLETED)
- [x] Initialize `git` repo (`git init`), verify `.env` and `.audio-ear-cache/` are ignored, create clean initial commit.
- [x] Add `.github/workflows/ci.yml` running `pytest` with `ffmpeg` installed on `ubuntu-latest`.
- [x] Publish public GitHub repo `https://github.com/VOfficial404/audio-ear-mcp` (`v0.1.0`), add `pyproject.toml` repository URLs, and provide one-line `uvx --from git+https://github.com/VOfficial404/audio-ear-mcp audio-ear-mcp` setup.

### P1 — High-Value Reliability & Zero-Key Capability (COMPLETED)
- [x] **MCP Native `AudioContent` Passthrough Provider (`AUDIO_EAR_PROVIDER=passthrough`)**: Full + sliced `AudioContent` return with `AUDIO_EAR_PASSTHROUGH_MAX_MB` size guard.
- [x] **Transient `503` Backoff Retry**: Automatic retry round with jitter in `providers/gemini.py` (`AUDIO_EAR_GEMINI_503_RETRIES` / `AUDIO_EAR_GEMINI_503_BACKOFF_SEC`).
- [x] **Async Job Pattern for Long Audio (>10 min)**: Automatic background execution above `AUDIO_EAR_ASYNC_THRESHOLD_SEC` + `get_audio_job_status(job_id)` MCP tool.

### P2 — Ecosystem Expansion
- [ ] **Zero-API-Key Local CPU Acoustic Mode**:
  - Optional extra (`[local-cpu]`) combining `SenseVoice-Small` (ASR + emotion + audio events) + `librosa` (BPM, key estimation, energy envelope) to produce a structured acoustic dossier for text-only host bots without any cloud key or GPU.
- [ ] **More Music & Library Adapters**:
  - QQ Music share link/metadata adapter, Navidrome/Subsonic personal library HTTP API matcher, optional Bilibili subtitle extraction alongside audio.
- [ ] **AstrBot Thin Voice-Bridge Example**:
  - Add `examples/astrbot-bridge/` documenting a ~50-line plugin for chat platforms whose host does not expose voice message file paths directly.
