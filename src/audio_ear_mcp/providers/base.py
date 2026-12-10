"""Abstract multimodal audio provider interface and structured prompt builders."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from ..models import AudioSourceInfo


class AudioProvider(ABC):
    name: str
    model: str

    @abstractmethod
    async def listen(
        self,
        audio_path: Path,
        mime_type: str,
        audio_format: str,
        prompt: str,
    ) -> str:
        """Send an audio file + prompt to a multimodal audio model and return text response."""


def build_analysis_prompt(
    source_info: AudioSourceInfo,
    mode: str,
    intent: str | None = None,
    lyrics: str | None = None,
) -> str:
    meta_lines = []
    if source_info.title:
        meta_lines.append(f"- Title: {source_info.title}")
    if source_info.artist:
        meta_lines.append(f"- Artist: {source_info.artist}")
    if source_info.album:
        meta_lines.append(f"- Album: {source_info.album}")
    if source_info.duration_sec is not None:
        meta_lines.append(f"- Audio clip duration: {source_info.duration_sec:.1f}s")
    meta_lines.append(f"- Coverage: {source_info.coverage}")
    if source_info.coverage_note:
        meta_lines.append(f"- Coverage note: {source_info.coverage_note}")

    meta_block = "\n".join(meta_lines)
    intent_block = f"\nUser's specific focus / intent:\n{intent}\n" if intent else ""
    lyrics_block = (
        f"\nReference lyrics (already stored separately; use as context only—do NOT copy the full lyrics back into your JSON, relying strictly on what you actually HEAR):\n{lyrics[:2500]}\n"
        if lyrics
        else ""
    )

    return f"""You are a deeply perceptive multimodal listener (attuned to human emotion, musical storytelling, vocal micro-expressions, and ambient atmosphere).
Listen carefully to the attached audio (mode: {mode}) and capture rich, grounded, human-perceptible listening notes.

Known metadata:
{meta_block}
{intent_block}{lyrics_block}
Strict rules:
1. Report ONLY what is genuinely audible in the provided audio. Never invent instruments, speech, ambient sounds, or sections beyond the clip's duration.
2. Prioritize grounded human-felt auditory perception over dry textbook jargon, WITHOUT inventing fictional plots or characters:
   - For music: capture emotional arc, subtle contrasts (e.g. bright beat hiding loneliness), vocal breathiness/tremor/lift, and 1-3 genuinely memorable moments with timestamps.
   - For voice notes / speech: capture vocal micro-expressions and subtext (tiredness, genuine smile, sighing, sarcasm, teasing, hesitation, voice tightening, background room feel).
   - For ambient / environment clips: capture vivid spatial & sensory texture (rain intensity, distance, warmth/chill, muffled indoor vs open outdoor, animal/crowd/street presence).
   - CRITICAL: NEVER invent fictional characters, storylines, or external world-settings (even if suggested by a video title). Keep `sensory_imagery` strictly to abstract acoustic space, temperature, brightness, and physical texture.
3. Return a valid JSON object ONLY (no extra prose outside JSON) with this exact schema:
{{
  "overview": "Natural, concise high-level summary of what is heard, its emotional core, and overall vibe.",
  "timeline": [
    {{"start": "00:00", "end": "00:15", "summary": "What happens acoustically/musically/vocally in this span."}}
  ],
  "audio_details": {{
    "vocals_or_speakers": "Speakers/singers, timbre, vocal micro-expressions (breath, sigh, tremor, smile, cadence, intimacy or tension).",
    "instrumentation_or_sfx": "Instruments, arrangement texture, and ambient/environmental sounds described clearly without unnecessary jargon.",
    "mood_and_tone": "Emotional temperature, underlying subtext, emotional contrast, and how it shifts.",
    "standout_moments": [
      "00:15 - Specific memorable acoustic or emotional moment that hits hardest."
    ],
    "sensory_imagery": "Abstract acoustic atmosphere only (space, temperature, brightness, texture — no fictional characters or plot)."
  }},
  "lyrics_or_transcript": "Concise spoken transcript (for speech) or brief notable spoken lines/hooks (for music; do NOT repeat full reference lyrics)."
}}
Keep timeline to at most 6-8 key sections and keep JSON concise. Write your analysis values in the same language as the user's intent if provided (default: Chinese if metadata/speech is Chinese, otherwise match the audio language).
"""


def build_detail_query_prompt(
    question: str,
    source_info: AudioSourceInfo,
    window_sec: tuple[float, float] | None = None,
    lyrics: str | None = None,
) -> str:
    if window_sec is not None:
        w0, w1 = window_sec
        window_note = (
            f"This clip was sliced from the original audio between {w0:.1f}s and {w1:.1f}s "
            f"(so 00:00 in this clip corresponds to {w0:.1f}s in the original track). "
            "Report timestamps in ORIGINAL track time."
        )
    else:
        window_note = "This is the full cached audio clip."

    lyrics_block = f"\nReference lyrics:\n{lyrics[:3000]}\n" if lyrics else ""
    return f"""You are re-listening closely to an audio clip to answer a specific follow-up question.
Context:
- Title: {source_info.title or 'Unknown'}
- Artist: {source_info.artist or 'Unknown'}
- Coverage: {source_info.coverage}
- Window note: {window_note}
{lyrics_block}
Question to answer strictly from what you hear:
{question}

Return a valid JSON object ONLY with this exact schema:
{{
  "answer": "Direct, detailed, evidence-grounded answer based strictly on what is audible. If something is unclear or absent, say so honestly.",
  "evidence_timestamps": ["00:12", "00:25"]
}}
"""


def parse_json_object(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    if not text:
        return None
    # Strip markdown fences if present
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None
