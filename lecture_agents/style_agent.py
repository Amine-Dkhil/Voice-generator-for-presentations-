"""Transcript → style.json (instructor speaking style profile)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent

from lecture_agents.config import pydantic_ai_model_id
from lecture_agents.models import StyleProfile

STYLE_SYSTEM = """You analyze raw lecture transcripts (auto-caption style). Produce a structured profile of how
THIS instructor speaks: tone, pacing, fillers, how they frame ideas, and how they interact with the audience.
Ground every field in patterns you actually see in the transcript — do not invent a generic professor.
The output will guide a narration agent that must sound like this instructor (spoken lecture, not essay).
"""


def run_style_agent(transcript_path: Path, style_out: Path) -> StyleProfile:
    transcript_text = transcript_path.read_text(encoding="utf-8", errors="replace")
    model = pydantic_ai_model_id()
    agent = Agent(model, system_prompt=STYLE_SYSTEM, output_type=StyleProfile)
    user = (
        "Below is the full lecture transcript. Extract the instructor's speaking style.\n\n---\n"
        f"{transcript_text}\n---"
    )
    result = agent.run_sync(user)
    profile = result.output
    style_out.write_text(
        json.dumps(profile.model_dump(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return profile


def load_style(style_path: Path) -> StyleProfile:
    return StyleProfile.model_validate_json(style_path.read_text(encoding="utf-8"))
