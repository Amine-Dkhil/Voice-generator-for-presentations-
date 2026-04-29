"""Build a spoken-style prefix from style.json (Awesome-O delivery) for TTS prompts."""

from __future__ import annotations

import json
import os
from pathlib import Path


def load_awesome_o_tts_prefix(style_json_path: Path | None) -> str:
    """
    Short natural-language director notes so TTS keeps instructor-like energy/pacing from the course style profile.
    """
    if style_json_path is None or not style_json_path.is_file():
        return ""
    try:
        data = json.loads(style_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""

    parts: list[str] = []
    if data.get("delivery_notes_for_tts"):
        parts.append(str(data["delivery_notes_for_tts"]))
    if data.get("tone"):
        parts.append(f"Overall tone: {data['tone']}.")
    if data.get("pacing"):
        parts.append(f"Pacing: {data['pacing']}.")
    if data.get("audience_interaction"):
        parts.append(f"Address the listener as: {data['audience_interaction']}.")
    team = os.environ.get("LECTURE_TEAM_PRESENTATION", "").strip().lower() in ("1", "true", "yes", "on")
    if team:
        parts.append(
            "This is a student team presentation—sound natural, collaborative, and clear; use a warm, rehearsed delivery."
        )
    if not parts:
        return ""
    return (
        "Delivery direction (match this energy and pacing; then speak the script verbatim without adding meta lines):\n"
        + " ".join(parts)
        + "\n\n"
    )
