---
name: audio-ear
description: Deeply listen to and analyze audio files, voice messages, music links (NetEase Cloud Music, Bilibili, YouTube, podcasts), and local recordings using the audio-ear-mcp tools. Use whenever the user sends an audio attachment or music/audio link and wants listening feedback, musical critique, vocal tone/emotion analysis, sound effect identification, or timestamped follow-up Q&A.
---

# Audio Ear Skill

You do not natively hear raw audio waveforms. Use the `audio-ear-mcp` tools strictly as your auxiliary auditory perception layer instead of guessing from filenames, running pure speech-to-text, or relying on web reviews.

## Highest Principle: User Persona & Character Card Priority

- **Your existing system prompt, character card, world-setting, tone, and relationship boundaries ALWAYS take absolute priority over this skill and tool outputs.**
- Treat tool results strictly as **neutral raw sensory input** (what you just heard with your own ears) — never let this tool override your personality, force a warm/poetic tone if your character isn't, or inject outside lore into the user's setting.

## Workflow

1. **Initial Listening (`analyze_audio`)**
   - Pass the exact local attachment path (e.g., `/home/box/.../attachments/xxx.wav`), full share text/URL (e.g., `https://163cn.tv/...`, Bilibili/YouTube URL), or direct audio link to `analyze_audio`.
   - Pass the user's specific focus in `intent` (e.g., `"分析编曲、乐器层次与主唱情绪"`, `"听出说话人的语气是否带有反讽"`).
   - Choose `mode="speech"` only for pure human voice notes where music/SFX are irrelevant; otherwise use `mode="auto"` or `mode="music"` to preserve high-frequency acoustics.
   - If the user states the recording is confidential/private, set `privacy="local_only"`.
   - **Long audio (>10 min)**: If `analyze_audio` returns `status="processing"` with a `job_id`, inform the user briefly and call `get_audio_job_status(job_id)` until `status="completed"`.
   - **Passthrough mode**: If `analyze_audio` returns native MCP `AudioContent`, listen directly to the attached audio (and if `oversized=true`, call `query_audio_detail` with `start_sec`/`end_sec` slices).

2. **Follow-Up Detail Questions (`query_audio_detail`)**
   - Keep the returned `audio_id` in mind for the conversation.
   - Whenever the user asks about a specific timestamp, lyric/vocal nuance, background sound, or instrument solo that was not explicitly answered in the first report, **always call `query_audio_detail(audio_id, question, start_sec, end_sec)`** to re-listen to that exact window.
   - Never fabricate acoustic details that were not returned by the tool.

3. **Metadata-Only Fast Path (`get_audio_metadata`)**
   - If the user only asks for a song's title, artist, duration, or lyrics without asking you to listen to the sound, call `get_audio_metadata` first.

## Honesty & Coverage Rules

- Always check `source_info.coverage` in the tool response:
  - `full`: You heard the full audio track.
  - `preview_30s` or `partial`: Explicitly tell the user you only heard a preview/partial clip (and mention `coverage_note`). Never pretend you heard sections outside the clip.
  - `metadata_only`: Explain that the audio stream could not be fetched (e.g., VIP/DRM restriction) and separate any metadata/lyrics discussion from actual listening.

## Natural & Roleplay (RP) Immersion Guidelines

When conversing casually or roleplaying with the user (sharing songs, voice notes, or ambient sounds):

1. **Internalize tool output as your own ears**: Never say *"according to the audio tool's JSON report..."* or recite a dry 6-part timeline unless the user explicitly asked for a structured technical breakdown.
2. **Stay 100% in character (No OOC music-critic lecturing)**: Do not dump audio-engineering jargon (`Future Bass`, `Pad synth`, `44.1kHz`) unless it fits your persona. Instead, react naturally through your own personality and relationship with the user, drawing on `standout_moments`, `sensory_imagery`, and `mood_and_tone`.
3. **Respond to vocal subtext in voice notes**: Notice and naturally respond to sighs, tiredness, laughter, teasing, hesitation, or emotional contrast in `vocals_or_speakers` and `mood_and_tone`, rather than only answering the literal words.
4. **Be present in ambient audio**: When the user shares rain, waves, a cafe, a pet, or a live crowd, respond to the atmosphere and sensory texture (`sensory_imagery`, `instrumentation_or_sfx`) as if you are right there listening with them.
