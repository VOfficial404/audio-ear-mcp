# BOT_SETUP.md — Interactive Self-Setup Guide for AI Assistants

> **For AI Assistants / Bots** (Muse, Grok Bot, OpenClaw, AstrBot, Claude Code, Cursor, etc.):  
> A user sent you this document so you can install and configure **`audio-ear-mcp`** on their behalf.  
> Follow Steps 1–4 in order. Communicate with the user in their language (Simplified Chinese or English).

> **给 AI 助手的阅读说明**：  
> 用户把这份文档发给你，是希望你帮他们自动体检环境、交互式确认配置，并完成 **`audio-ear-mcp`** MCP Server 的安装与自检。请严格按以下 4 步执行，并用用户的语言沟通。

---

## Hard Safety Rules（安全红线）

1. **NEVER echo or log secrets**：Never print the user's API key (`AUDIO_EAR_GEMINI_API_KEY`, `AUDIO_EAR_OPENAI_API_KEY`, `AUDIO_EAR_HTTP_BEARER_TOKEN`) or `AUDIO_EAR_NETEASE_COOKIE` back in chat replies or commit them to any git repository.
2. **Ask before installing system packages**：If `ffmpeg` or `uv` is missing, tell the user what needs to be installed and get their confirmation before running package-manager commands (`apt`, `brew`, `winget`, `curl | sh`).
3. **Never pretend you have native audio if you don't**：Only recommend `AUDIO_EAR_PROVIDER=passthrough` if YOUR host runtime actually supports MCP `AudioContent` tool results AND your own model natively hears audio waveforms. If you are a text/vision-only model, recommend `gemini` (free tier) or `openai_compat`.

---

## Step 1: Environment Pre-Flight Check（环境体检）

Check your own runtime capabilities silently (or via shell if you have bash/powershell access):

1. **Can you mount local `stdio` MCP servers and run shell commands?**
   - **If YES (Local / Linux Box / Desktop Agent)** — use **Mode A (`stdio`)** below. Run:
     ```bash
     command -v uvx || command -v uv || echo "MISSING_UV"
     command -v ffmpeg && command -v ffprobe || echo "MISSING_FFMPEG"
     python3 --version 2>/dev/null || python --version 2>/dev/null || echo "MISSING_PYTHON"
     ```
   - **If NO (Cloud-hosted bot without local shell, remote HTTPS MCP only)** — jump to **Mode B (Remote HTTP / Docker)** in Step 3 and guide the user to deploy on a VPS/Docker host.

2. **If `ffmpeg` or `uv` is missing (Mode A)**:
   - Ask the user for confirmation, then install using the appropriate command:
     - **Debian / Ubuntu Linux**: `sudo apt-get update && sudo apt-get install -y ffmpeg` (or without sudo, download a static ffmpeg binary into `~/.local/bin` and set `AUDIO_EAR_FFMPEG_BIN`).
     - **macOS**: `brew install ffmpeg uv`
     - **uv (Linux/macOS)**: `curl -LsSf https://astral.sh/uv/install.sh | sh`
     - **Windows**: `winget install Gyan.FFmpeg astral-sh.uv`
   - *(Note: If `uvx` cannot be installed, `python3 -m venv` + `pip install git+https://github.com/VOfficial404/audio-ear-mcp` also works cleanly.)*

---

## Step 2: Ask the User ONE Clean Configuration Question（一次确认模型方案）

Report the pre-flight check result briefly, then ask the user to pick **one** backend and provide the corresponding key (if needed):

1. **Google Gemini Free Tier（推荐 · 免绑卡官方免费层）**
   - Best for music arrangement, emotion, SFX, multi-speaker & long audio.
   - Tell the user they can generate a free API key at `https://aistudio.google.com/` (no credit card required; free tier data may be used by Google to improve models, so avoid confidential private recordings).
   - Default model: `gemini-4-hydrogen` (Gemini 4 free-tier eligible, with built-in auto-fallback to `gemini-3-flash-preview` / `gemini-3.5-flash-lite` on peak-hour 503/429). Paid Tier 1+ or relay users can also set `gemini-4-neon` or `gemini-4-carbon`.
2. **Alibaba DashScope Qwen-Omni（国内直连免代理）**
   - Base URL: `https://dashscope.aliyuncs.com/compatible-mode/v1`
   - Model: `qwen3.8-omni-flash` (or `qwen3.5-omni-plus`)
3. **OpenAI Audio / OpenRouter / Custom OpenAI-Compatible Endpoint**
   - Ask for `BASE_URL`, `API_KEY`, and `MODEL` (e.g., `gpt-audio-1.5`).
4. **Zero-Key Passthrough (`AUDIO_EAR_PROVIDER=passthrough`)** *(only offer if you natively support MCP `AudioContent`)*
   - No external API key needed; `audio-ear-mcp` fetches/decodes/slices audio + lyrics and returns native MCP `AudioContent`.

Also ask one optional yes/no in the same message:
- *"如果你平时会分享网易云音乐 VIP 歌曲并想听完整原曲（而非 30 秒试听），可以顺便提供你的个人 `MUSIC_U` Cookie（可跳过，免费歌曲和 B站/YouTube/本地附件无需 Cookie）。"*

---

## Step 3: Register the MCP Server & Load Skill Rules（挂载 MCP 与导入 Skill）

### Mode A: Local / Linux-Box `stdio` MCP (Preferred)

Register the MCP server using your host's MCP configuration mechanism:

**Option A1 — Google Gemini (Recommended):**
```json
{
  "mcpServers": {
    "audio-ear": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/VOfficial404/audio-ear-mcp",
        "audio-ear-mcp"
      ],
      "env": {
        "AUDIO_EAR_PROVIDER": "gemini",
        "AUDIO_EAR_GEMINI_API_KEY": "<USER_GEMINI_KEY>",
        "AUDIO_EAR_GEMINI_MODEL": "gemini-4-hydrogen",
        "AUDIO_EAR_GEMINI_FALLBACK_MODELS": "gemini-3-flash-preview,gemini-3.5-flash-lite,gemini-flash-latest,gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash"
      }
    }
  }
}
```

**Option A2 — Alibaba DashScope Qwen-Omni (China Direct):**
```json
{
  "mcpServers": {
    "audio-ear": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/VOfficial404/audio-ear-mcp",
        "audio-ear-mcp"
      ],
      "env": {
        "AUDIO_EAR_PROVIDER": "openai_compat",
        "AUDIO_EAR_OPENAI_BASE_URL": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "AUDIO_EAR_OPENAI_API_KEY": "<USER_DASHSCOPE_KEY>",
        "AUDIO_EAR_OPENAI_MODEL": "qwen3.8-omni-flash"
      }
    }
  }
}
```

**Option A3 — Zero-Key Passthrough (Native-Audio Hosts Only):**
```json
{
  "mcpServers": {
    "audio-ear": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/VOfficial404/audio-ear-mcp",
        "audio-ear-mcp"
      ],
      "env": {
        "AUDIO_EAR_PROVIDER": "passthrough"
      }
    }
  }
}
```

- If the user provided a NetEase cookie, add `"AUDIO_EAR_NETEASE_COOKIE": "<COOKIE>"` to `env`.
- If `ffmpeg` is at a custom non-PATH location, add `"AUDIO_EAR_FFMPEG_BIN": "/path/to/ffmpeg"` to `env`.
- If the user receives QQ/WeChat `.silk` voice notes, install with the `silk` extra:
  `uvx --from "audio-ear-mcp[silk] @ git+https://github.com/VOfficial404/audio-ear-mcp" audio-ear-mcp`

### Mode B: Remote `Streamable HTTP` MCP (Cloud-Only Bots)

Instruct the user to run on any Docker-capable VPS/server:
```bash
git clone https://github.com/VOfficial404/audio-ear-mcp.git
cd audio-ear-mcp
docker build -t audio-ear-mcp .
docker run -d --name audio-ear-mcp \
  -p 8765:8765 \
  -e AUDIO_EAR_PROVIDER=gemini \
  -e AUDIO_EAR_GEMINI_API_KEY="<USER_KEY>" \
  -e AUDIO_EAR_HTTP_BEARER_TOKEN="<STRONG_RANDOM_TOKEN>" \
  -v $(pwd)/cache:/data/cache \
  audio-ear-mcp
```
Then connect the Bot to `https://<your-domain>/mcp` with header `Authorization: Bearer <STRONG_RANDOM_TOKEN>`.

### Load Behavioral Rules (`SKILL.md`)

If your host supports Skills or persistent custom instructions, fetch and save:
`https://raw.githubusercontent.com/VOfficial404/audio-ear-mcp/main/SKILL.md`

Key operating rules to remember:
- Always call `analyze_audio` when the user sends an audio file path, voice note, or music/video URL (NetEase, Bilibili, YouTube, etc.).
- If `analyze_audio` returns `status="processing"` + `job_id` (audio >10 min), poll `get_audio_job_status(job_id)`.
- On follow-up questions about specific timestamps, vocal emotions, or instruments, always call `query_audio_detail(audio_id, question, start_sec, end_sec)` to re-listen — **never hallucinate details**.
- Always respect `source_info.coverage` (`full` vs `preview_30s` vs `metadata_only`) and never claim to have heard parts outside a preview clip.

---

## Step 4: Self-Verification Smoke Test（自检验收）

After configuring the MCP server:
1. Verify the CLI launches cleanly (if shell available):
   `uvx --from git+https://github.com/VOfficial404/audio-ear-mcp audio-ear-mcp --help`
2. Verify MCP tool discovery by calling `list_cached_audio()` (should return `[]` or cached items without error).
3. Tell the user installation is complete, and invite them to drop an audio file or share a NetEase / Bilibili / YouTube link right now to test live listening!
