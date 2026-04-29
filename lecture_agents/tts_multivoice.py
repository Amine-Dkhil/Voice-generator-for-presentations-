"""Per-slide TTS with speaker cast: Gemini prebuilt voices OR ElevenLabs cloned voice IDs."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from google import genai
from google.genai import types

from lecture_agents.config import gemini_api_key
from lecture_agents.models import SlideNarrationDocument
from lecture_agents.tts_gemini import (
    DEFAULT_TTS_MODEL,
    _collect_audio_parts,
    _parts_to_single_mp3,
)
from lecture_agents.voice_cast import VoiceCastConfig, load_voice_cast


def _gemini_tts_one(
    *,
    text: str,
    voice_name: str,
    out_mp3: Path,
    style_json_path: Path | None,
    model: str,
) -> None:
    """Single slide via Gemini preview TTS (same as tts_gemini single iteration)."""
    client = genai.Client(api_key=gemini_api_key())
    prefix = load_awesome_o_tts_prefix(style_json_path)
    prompt = (
        f"{prefix}"
        "Read the following narration aloud verbatim as one continuous voice. "
        "Do not add meta commentary, apologies, or slide numbers unless they appear in the script.\n\n"
        f"{text}"
    )
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["audio"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        ),
    )
    if not response.candidates:
        raise RuntimeError("TTS returned no candidates (blocked or empty). Check API key and model availability.")
    parts = _collect_audio_parts(response)
    _parts_to_single_mp3(parts, out_mp3)


def _elevenlabs_tts_one(
    *,
    text: str,
    voice_id: str,
    out_mp3: Path,
    style_json_path: Path | None,
    model_id: str,
    api_key: str,
) -> None:
    """Synthesize one MP3 via ElevenLabs REST API (urllib only—no extra SDK required)."""
    # ElevenLabs text-to-speech has no separate "instruction" channel; any prefix becomes spoken content.
    # Keep only the narration script to avoid reading internal style directions aloud.
    full_text = text.strip()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = json.dumps(
        {
            "model_id": model_id,
            "text": full_text,
            "voice_settings": {
                # Slightly lower stability + higher style gives more natural prosody variation.
                "stability": 0.35,
                "similarity_boost": 0.8,
                "style": 0.6,
                "use_speaker_boost": True,
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        raise RuntimeError(f"ElevenLabs TTS HTTP {e.code}: {body}") from e
    if not raw:
        raise RuntimeError("ElevenLabs returned empty audio.")
    out_mp3.write_bytes(raw)


def _resolve_speaker_id(cast: VoiceCastConfig, slide_index: int) -> str:
    key = str(slide_index)
    sid = cast.slide_voice.get(key)
    if sid is None and cast.default_speaker:
        return cast.default_speaker
    if sid is None:
        raise RuntimeError(
            f"voice_cast: no speaker for slide {slide_index} and no default_speaker. "
            f"Add \"{key}\" to slide_voice."
        )
    return sid


def synthesize_slide_audios_with_cast(
    narration_path: Path,
    audio_dir: Path,
    cast_config_path: Path,
    *,
    style_json_path: Path | None = None,
) -> list[Path]:
    """
    Read slide_description_narration.json and voice_cast.json; emit audio/slide_NNN.mp3 with per-slide voice.
    """
    doc = SlideNarrationDocument.model_validate_json(narration_path.read_text(encoding="utf-8"))
    cast = load_voice_cast(cast_config_path)
    audio_dir.mkdir(parents=True, exist_ok=True)

    provider = cast.provider.lower().strip()
    gemini_model = (cast.gemini_tts_model or os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_TTS_MODEL).strip()
    eleven_key = (os.environ.get("ELEVENLABS_API_KEY") or "").strip()
    if provider == "elevenlabs" and not eleven_key:
        raise RuntimeError(
            "Set ELEVENLABS_API_KEY in .env for ElevenLabs voices. "
            "Create instant voice clones from your samples in the ElevenLabs dashboard (or API), then put voice IDs in voice_cast.json."
        )

    out_paths: list[Path] = []
    for slide in sorted(doc.slides, key=lambda s: s.slide_index):
        text = slide.narration.strip()
        if not text:
            raise RuntimeError(f"Empty narration for slide {slide.slide_index}")

        sid = _resolve_speaker_id(cast, slide.slide_index)
        speaker = cast.speakers[sid]
        out_mp3 = audio_dir / f"slide_{slide.slide_index:03d}.mp3"

        if provider == "gemini":
            voice = (speaker.gemini_voice or "").strip()
            if not voice:
                raise RuntimeError(f"Speaker {sid!r} has no gemini_voice")
            _gemini_tts_one(
                text=text,
                voice_name=voice,
                out_mp3=out_mp3,
                style_json_path=style_json_path,
                model=gemini_model,
            )
        else:
            vid = (speaker.elevenlabs_voice_id or "").strip()
            if not vid:
                raise RuntimeError(f"Speaker {sid!r} has no elevenlabs_voice_id")
            _elevenlabs_tts_one(
                text=text,
                voice_id=vid,
                out_mp3=out_mp3,
                style_json_path=style_json_path,
                model_id=cast.elevenlabs_model_id,
                api_key=eleven_key,
            )
        out_paths.append(out_mp3)

    return out_paths
