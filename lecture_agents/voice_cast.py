"""voice_cast.json — map slides to speakers (Gemini prebuilt voice OR ElevenLabs voice_id)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field, model_validator


class SpeakerVoice(BaseModel):
    """One logical speaker (e.g. Kenza). Set either gemini_voice OR elevenlabs_voice_id."""

    gemini_voice: str | None = Field(
        default=None,
        description="Gemini prebuilt TTS name, e.g. Kore, Charon, Puck.",
    )
    elevenlabs_voice_id: str | None = Field(
        default=None,
        description="Voice ID from ElevenLabs (dashboard or IVC API after uploading samples).",
    )

    @model_validator(mode="after")
    def at_least_one_voice(self) -> SpeakerVoice:
        if not self.gemini_voice and not self.elevenlabs_voice_id:
            raise ValueError("Each speaker needs gemini_voice (Gemini) or elevenlabs_voice_id (ElevenLabs).")
        return self


class VoiceCastConfig(BaseModel):
    """
    provider:
      - gemini: use PrebuiltVoiceConfig per slide (no custom samples; pick closest voices).
      - elevenlabs: use your cloned voices (create clones from samples in ElevenLabs, then paste voice IDs here).
    """

    provider: str = Field(description="'gemini' or 'elevenlabs'")
    speakers: dict[str, SpeakerVoice] = Field(
        description="Speaker id -> voice mapping (e.g. kenza, amine)."
    )
    slide_voice: dict[str, str] = Field(
        description="Slide index (1-based string key) -> speaker id.",
    )
    default_speaker: str | None = Field(
        default=None,
        description="Used when a slide index is missing from slide_voice.",
    )
    gemini_tts_model: str | None = Field(
        default=None,
        description="Override GEMINI_TTS_MODEL for this cast.",
    )
    elevenlabs_model_id: str = Field(
        default="eleven_multilingual_v2",
        description="ElevenLabs model for synthesis.",
    )

    @model_validator(mode="after")
    def check_speakers_exist(self) -> VoiceCastConfig:
        p = self.provider.lower().strip()
        if p not in ("gemini", "elevenlabs"):
            raise ValueError("provider must be 'gemini' or 'elevenlabs'")
        for slide_key, sid in self.slide_voice.items():
            if sid not in self.speakers:
                raise ValueError(f"slide_voice[{slide_key}] references unknown speaker {sid!r}")
        if self.default_speaker and self.default_speaker not in self.speakers:
            raise ValueError(f"default_speaker {self.default_speaker!r} not in speakers")
        for sid, sv in self.speakers.items():
            if p == "gemini" and not sv.gemini_voice:
                raise ValueError(f"Speaker {sid!r} needs gemini_voice for provider=gemini")
            if p == "elevenlabs" and not sv.elevenlabs_voice_id:
                raise ValueError(f"Speaker {sid!r} needs elevenlabs_voice_id for provider=elevenlabs")
        return self


def load_voice_cast(path: Path) -> VoiceCastConfig:
    data = json.loads(path.read_text(encoding="utf-8"))
    return VoiceCastConfig.model_validate(data)
