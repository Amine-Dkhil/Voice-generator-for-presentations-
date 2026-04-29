"""slide_description.json → premise.json."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent

from lecture_agents.config import pydantic_ai_model_id
from lecture_agents.models import LecturePremise, SlideDescriptionDocument

PREMISE_SYSTEM = """You write a structured lecture premise (like a syllabus-level contract) using ONLY the slide
descriptions as evidence. Infer the thesis, scope, learning objectives, and audience. Stay faithful to the deck;
do not import outside topics. Include at least one concrete learning objective and at least one key takeaway.
"""


def run_premise_agent(
    slide_description_path: Path,
    premise_out: Path,
    *,
    background_context: str | None = None,
) -> LecturePremise:
    doc = SlideDescriptionDocument.model_validate_json(slide_description_path.read_text(encoding="utf-8"))
    model = pydantic_ai_model_id()
    agent = Agent(model, system_prompt=PREMISE_SYSTEM, output_type=LecturePremise)
    payload = json.dumps(doc.model_dump(), indent=2, ensure_ascii=False)
    pre = "Here is slide_description.json for one lecture deck. Produce premise.json content.\n\n"
    if background_context and background_context.strip():
        pre += (
            "=== Optional project background (slides are the ground truth; use background only to sharpen scope) ===\n"
            f"{background_context.strip()}\n\n"
        )
    result = agent.run_sync(pre + payload)
    premise = result.output
    premise_out.write_text(
        json.dumps(premise.model_dump(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return premise
