# audio-ear-mcp

[![CI](https://github.com/VOfficial404/audio-ear-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/VOfficial404/audio-ear-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

**简体中文** | [English](./README.md) | [🤖 给 Bot 的自动安装指南 (BOT_SETUP.md)](./BOT_SETUP.md)

通用**双模 MCP Server（`stdio` + `Streamable HTTP`）与 Agent Skill**，让任意 AI 助手（Muse / Grok Bot、AstrBot、Claude Desktop、Cursor、OpenClaw 等）零宿主插件即可拥有**深度多模态音频听觉**——不仅能转文字，更能真正听懂**音乐编曲与旋律、唱腔情绪、语气反讽、环境音效、多说话人区分**，并支持按时间戳切片重听。

---

## 最快安装法：直接让你的 Bot 自己读文档装好！

如果你的 AI 助手支持读取网页并配置 MCP（如 Muse / Grok Bot、OpenClaw、Claude Code 等），**不需要手动改配置**，直接把下面这句话发给你的 Bot 即可：

> 请阅读 `https://raw.githubusercontent.com/VOfficial404/audio-ear-mcp/main/BOT_SETUP.md`，按里面的步骤帮我检查环境并安装配置 `audio-ear-mcp`。

Bot 会自动体检 `ffmpeg` / `uvx`，询问你偏好的免费或自有模型并安全完成 MCP 挂载与自检。

---

## 为什么需要它？

绝大多数聊天机器人和 AI Agent 要么完全“听不到”音频，要么只内置了纯语音转文字（Whisper）：遇到纯音乐直接幻觉胡说，遇到语音条也丢光了语气、情绪、停顿、乐器和环境音。

`audio-ear-mcp` 作为一套可插拔的**“多模态耳朵”**解决这些问题：
- **零宿主插件**：标准 MCP 协议即插即用。本地/沙箱 Bot 走 `stdio` 直接零拷贝读取落盘附件（如 `/home/box/.../attachments/*.wav`）；纯云端 Bot 或多 Bot 共用走 `Streamable HTTP` + Docker。
- **防幻觉两阶段听感**：
  1. `analyze_audio`：完成采集、分场景转码、SHA256 缓存（生成 `audio_id`）并返回结构化深度听感报告，同时**诚实标注 `coverage`（`full` / `preview_30s` / `metadata_only`）**。
  2. `query_audio_detail`：当用户追问某个时间点的乐器、情绪或唱腔细节时，用 `ffmpeg` 精确裁剪 `[start_sec, end_sec]` 重听作答，彻底杜绝主模型脑补。
- **全渠道音频采集**：
  - 本地音频文件（WAV / MP3 / OGG / FLAC / M4A，及可选 `pilk` 解码 QQ/微信 SILK v3 语音条）
  - **网易云音乐**分享文案与短链（`163cn.tv` / `music.163.com`），自动融合**完整原曲 + 日/中双语时间戳 LRC 歌词 + 元数据**，支持个人本地无损曲库优先匹配与私有 Cookie 配置
  - B站、YouTube、SoundCloud、播客等公开媒体（基于 `yt-dlp`）
  - 公开音频直链（内置 SSRF 内网防护与体积上限）
- **超长音频防超时**：超过 `10 分钟`（可配）自动转入后台异步任务，立即返回 `job_id`，通过 `get_audio_job_status` 查结果，避免触发宿主 30–60 秒 MCP 超时。
- **混合模型路由 + 零 Key 透传**：支持 **Google Gemini（有免绑卡官方免费层）**、**阿里云 DashScope Qwen-Omni**、**OpenAI Audio**、**OpenRouter / 中转站**、**宿主内置原生音频零 Key 透传（`passthrough`）**，以及严格不出本地的 **`privacy="local_only"`** 本地私有模型。

---

## 支持的多模态音频模型

| 方案 / 后端 | `AUDIO_EAR_PROVIDER` | 推荐模型名 | 适用场景与特点 |
| :--- | :--- | :--- | :--- |
| **Google Gemini** *（综合首选）* | `gemini` | `gemini-4-hydrogen`（免费层首位）、`gemini-3-flash-preview`、`gemini-3.5-flash-lite`；付费/中转可选旗舰 `gemini-4-neon` / `gemini-4-carbon` | 音乐编曲、音效、情绪、多说话人与长音频听感第一梯队；[Google AI Studio](https://aistudio.google.com/) 提供免绑卡官方免费层，内置 `404`/`429`/`503` 自动回退与重试 |
| **阿里云百炼 DashScope（Qwen-Omni）** | `openai_compat` | `qwen3.8-omni-flash`、`qwen3.5-omni-plus`（旧版 `qwen-omni-turbo`） | 国内直连免代理，中文口语语气与歌词理解极佳 |
| **OpenAI Audio** | `openai_compat` | `gpt-audio-1.5`、`gpt-audio`、`gpt-4o-audio-preview` | 标准 OpenAI `input_audio` 生态 |
| **宿主自带原生音频（零外部 API Key）** | `passthrough` | 宿主自己的内置多模态模型 | 零外部 Key！直接通过 MCP 原生 `AudioContent` 把音频与歌词元数据交给支持原生听觉的宿主 |
| **本地私有部署（vLLM / SGLang）** | `privacy="local_only"` | `Qwen2.5-Omni-7B`、`Qwen3-Omni` | 敏感/私密录音强制走本地端点，绝不外发云端 |

---

## 手动快速上手

### 环境要求
- Python 3.11+（或 `uv` / `uvx`）
- `ffmpeg` 与 `ffprobe`（位于 `PATH` 中，或通过 `AUDIO_EAR_FFMPEG_BIN` 指定）

### 方式 A：本地 / 沙箱 Bot（`stdio` 模式，推荐）

适用于会把附件落盘到本机或 Linux 容器的 Bot（如 Muse / Grok Bot、AstrBot、Claude Desktop、Cursor 等）：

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
        "AUDIO_EAR_GEMINI_API_KEY": "你的AI Studio免费Key",
        "AUDIO_EAR_GEMINI_MODEL": "gemini-4-hydrogen",
        "AUDIO_EAR_NETEASE_COOKIE": "可选：你的个人网易云MUSIC_U"
      }
    }
  }
}
```

> **使用阿里云 DashScope（国内直连）？** 只需将 `env` 改为：
> - `AUDIO_EAR_PROVIDER=openai_compat`
> - `AUDIO_EAR_OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`
> - `AUDIO_EAR_OPENAI_API_KEY=sk-...`
> - `AUDIO_EAR_OPENAI_MODEL=qwen3.8-omni-flash`
>
> **使用宿主原生音频（零外部 Key）？** 将 `AUDIO_EAR_PROVIDER` 设为 `passthrough` 并省略 API Key 即可。

### 方式 B：远程共享部署（`Streamable HTTP` + Docker）

适用于纯云端托管 Bot，或希望把个人 Cookie / 本地曲库隔离在自有 VPS 上供多个 Bot 共用：

```bash
docker build -t audio-ear-mcp .
docker run -d --name audio-ear-mcp \
  -p 8765:8765 \
  -e AUDIO_EAR_PROVIDER=gemini \
  -e AUDIO_EAR_GEMINI_API_KEY=你的Key \
  -e AUDIO_EAR_HTTP_BEARER_TOKEN=请换成强随机密钥 \
  -v $(pwd)/cache:/data/cache \
  audio-ear-mcp
```

在 Bot 中连接 `https://你的域名/mcp`，请求头携带 `Authorization: Bearer 请换成强随机密钥`。

---

## 暴露的 5 个 MCP 工具

| 工具名 | 作用 |
| :--- | :--- |
| `analyze_audio(source, intent?, mode?, privacy?)` | 采集并深度聆听音频（路径 / 链接 / 网易云分享文案），返回结构化听感与 `audio_id`（超 10 分钟自动返回异步 `job_id`；`passthrough` 模式直接返回 `AudioContent`） |
| `query_audio_detail(audio_id, question, start_sec?, end_sec?, privacy?)` | 围绕已缓存音频或精确 `[start_sec, end_sec]` 区间重听回答细节追问（`passthrough` 模式返回对应切片的 `AudioContent`） |
| `get_audio_job_status(job_id)` | 查询超长音频后台异步任务的执行状态与分析结果 |
| `get_audio_metadata(source)` | 轻量秒查歌曲元信息与 LRC 歌词（不消耗多模态推理） |
| `list_cached_audio(limit?)` | 查看当前缓存中的 `audio_id` 列表，便于跨多轮回溯或对比 |

## 配套 Agent Skill 与 QQ/微信语音解码

- **Agent Skill**：将同仓 [SKILL.md](./SKILL.md) 放入助手的 Skills 目录（或系统提示词），可规范主模型在追问时调用切片重听，并严格遵守 `coverage` 诚实原则。
- **QQ / 微信 SILK v3 语音条解码（可选依赖）**：
  ```bash
  pip install "audio-ear-mcp[silk]"
  ```

## 安全与隐私说明

- `AUDIO_EAR_NETEASE_COOKIE` 仅限个人私有自托管实例使用；公网暴露 HTTP MCP 时务必设置 `AUDIO_EAR_HTTP_BEARER_TOKEN`。
- 默认开启 SSRF 防护（`AUDIO_EAR_BLOCK_PRIVATE_URLS=true`），阻止抓取 `localhost` 与内网 IP。
- 多人共享机器可配置 `AUDIO_EAR_ALLOWED_MEDIA_DIRS` 限制可读取的本地目录。
- Google AI Studio 免费层数据可能被用于模型改进，私人敏感录音请使用 `privacy="local_only"` 配合本地模型或付费隐私保障层。
