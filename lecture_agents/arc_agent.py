"""premise.json + slide_description.json → arc.json."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent

from lecture_agents.config import pydantic_ai_model_id
from lecture_agents.models import LectureArc, LecturePremise, SlideDescriptionDocument

ARC_SYSTEM = """You design a coherent teaching arc: how the lecture flows, major phases, and how ideas build.
Use the premise as the north star and slide descriptions as ground truth. Provide at least one phase; phases must
partition or cover the slide indices consistently with the deck (slide indices are 1-based). Explain how the narrative
progresses from opening to close.
"""


def run_arc_agent(
    premise_path: Path,
    slide_description_path: Path,
    arc_out: Path,
    *,
    background_context: str | None = None,
) -> LectureArc:
    premise = LecturePremise.model_validate_json(premise_path.read_text(encoding="utf-8"))
    slides_doc = SlideDescriptionDocument.model_validate_json(slide_description_path.read_text(encoding="utf-8"))
    model = pydantic_ai_model_id()
    agent = Agent(model, system_prompt=ARC_SYSTEM, output_type=LectureArc)
    bundle = {
        "premise": premise.model_dump(),
        "slide_description": slides_doc.model_dump(),
    }
    head = "Use BOTH inputs below. The arc must be consistent with the premise and the slide content.\n\n"
    if background_context and background_context.strip():
        head += (
            "=== Optional project background (slides are the ground truth) ===\n"
            f"{background_context.strip()}\n\n"
        )
    result = agent.run_sync(
        head
        + json.dumps(bundle, indent=2, ensure_ascii=False)
    )
    arc = result.output
    arc_out.write_text(json.dumps(arc.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return arc
