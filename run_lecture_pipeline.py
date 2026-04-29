#!/usr/bin/env python3
"""
Homework pipeline (exact stage order):

1. Style agent: transcript file -> style.json (repo root)
2. projects/project_YYYYMMDD_HHMMSS/
3. Rasterize PDF -> project/slide_images/slide_NNN.png
4. Slide description agent -> slide_description.json (chained)
5. Premise agent -> premise.json
6. Arc agent -> arc.json
7. Narration agent -> slide_description_narration.json
8. TTS -> project/audio/slide_NNN.mp3
9. Video -> <PDF stem>.mp4 at repo root (same basename as the PDF; e.g. Lecture_17_AI_screenplays.mp4)

Requires GEMINI_API_KEY (or GOOGLE_API_KEY), ffmpeg on PATH, and dependencies from requirements.txt.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path

from lecture_agents.arc_agent import run_arc_agent
from lecture_agents.config import load_env, repo_root
from lecture_agents.models import SlideDescriptionDocument
from lecture_agents.narration_agent import run_narration_agent
from lecture_agents.pdf_rasterize import extract_pdf_text, pdf_page_count, rasterize_pdf
from lecture_agents.premise_agent import run_premise_agent
from lecture_agents.slide_description_agent import run_slide_descriptions
from lecture_agents.style_agent import load_style, run_style_agent
from lecture_agents.tts_gemini import synthesize_slide_audios
from lecture_agents.tts_multivoice import synthesize_slide_audios_with_cast
from lecture_agents.video_ffmpeg import build_lecture_video


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lecture PDF to narrated video pipeline.")
    parser.add_argument(
        "--pdf",
        type=Path,
        required=True,
        help="Path to slide PDF (required).",
    )
    parser.add_argument(
        "--transcript",
        type=Path,
        default=None,
        help="Optional transcript to regenerate style.json. If omitted, default Awesome-O style profile is used.",
    )
    parser.add_argument(
        "--style-profile",
        type=Path,
        default=Path("awesome_o_style.json"),
        help="Fallback style profile JSON (default: awesome_o_style.json). Used when --transcript is not provided.",
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=None,
        help="Existing project folder to resume (e.g. projects/project_20260405_120000).",
    )
    parser.add_argument(
        "--force-style",
        action="store_true",
        help="Regenerate style.json even if it exists.",
    )
    parser.add_argument(
        "--skip-tts",
        action="store_true",
        help="DEV ONLY: stop after JSON (skips HW steps 8-9). Not used for the graded deliverable.",
    )
    parser.add_argument(
        "--skip-video",
        action="store_true",
        help="DEV ONLY: skip step 9 after MP3s exist. Not used for the graded deliverable.",
    )
    parser.add_argument(
        "--max-slides",
        type=int,
        default=None,
        metavar="N",
        help="Rasterize and process only the first N pages (e.g. 9 to skip appendix).",
    )
    parser.add_argument(
        "--background-pdf",
        type=Path,
        default=None,
        help="Optional PDF whose text is passed to agents as project background (not shown as slides).",
    )
    parser.add_argument(
        "--target-minutes",
        type=float,
        default=None,
        help="Target total video length in minutes; sets per-slide narration length hints (e.g. 8 for 7–10 min decks).",
    )
    parser.add_argument(
        "--team-presentation",
        action="store_true",
        help="Narration as a student team (we/us); pre-recorded presentation for professor—not a solo lecture.",
    )
    parser.add_argument(
        "--tts-cast",
        type=Path,
        default=None,
        metavar="PATH",
        help="voice_cast.json: per-slide speaker map. provider=gemini (prebuilt voices) or elevenlabs (your cloned voice IDs).",
    )
    parser.add_argument(
        "--speaker-plan",
        type=Path,
        default=None,
        metavar="PATH",
        help="Optional JSON with speaking segments for narration handoffs (e.g. Kenza 1-3, Paul 4-7, Amine 8-9).",
    )
    args = parser.parse_args()

    load_env()
    if args.target_minutes is not None and args.target_minutes > 0:
        os.environ["LECTURE_TARGET_MINUTES"] = str(args.target_minutes)
    if args.team_presentation:
        os.environ["LECTURE_TEAM_PRESENTATION"] = "1"
    root = repo_root()
    if args.speaker_plan is not None:
        sp = (root / args.speaker_plan).resolve() if not args.speaker_plan.is_absolute() else args.speaker_plan
        if not sp.is_file():
            raise SystemExit(f"Speaker plan not found: {sp}")
        os.environ["LECTURE_SPEAKER_PLAN_JSON"] = sp.read_text(encoding="utf-8")
    pdf = (root / args.pdf).resolve() if not args.pdf.is_absolute() else args.pdf
    transcript = None
    if args.transcript is not None:
        transcript = (root / args.transcript).resolve() if not args.transcript.is_absolute() else args.transcript
    style_profile = (root / args.style_profile).resolve() if not args.style_profile.is_absolute() else args.style_profile
    # Assignment: style.json must live at repository root (single canonical path).
    style_out = (root / "style.json").resolve()

    if not pdf.is_file():
        raise SystemExit(f"PDF not found: {pdf}")
    if transcript is not None and not transcript.is_file():
        raise SystemExit(f"Transcript not found: {transcript}")
    if not style_profile.is_file():
        raise SystemExit(f"Style profile not found: {style_profile}")

    background_text = ""
    if args.background_pdf is not None:
        bg_path = (root / args.background_pdf).resolve() if not args.background_pdf.is_absolute() else args.background_pdf
        if not bg_path.is_file():
            raise SystemExit(f"Background PDF not found: {bg_path}")
        print(f"Loading background text from {bg_path.name} ...")
        background_text = extract_pdf_text(bg_path)

    # 1) Style
    if args.force_style or not style_out.is_file():
        if transcript is not None:
            print("Running style agent from transcript...")
            run_style_agent(transcript, style_out)
        else:
            print(f"Using fallback style profile: {style_profile.name}")
            style_out.write_text(style_profile.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        print(f"Using existing {style_out.name} (use --force-style to regenerate).")
    load_style(style_out)

    # 2) Project folder
    projects = root / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    if args.project is not None:
        project_dir = (root / args.project).resolve() if not args.project.is_absolute() else args.project
        if not project_dir.is_dir():
            raise SystemExit(f"Project folder not found: {project_dir}")
        project_id = project_dir.name
    else:
        project_id = f"project_{_stamp()}"
        project_dir = projects / project_id
        project_dir.mkdir(parents=False)

    slide_images = project_dir / "slide_images"
    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    # Empty slide_images/ is OK per HW; rasterize will populate PNGs.
    slide_images.mkdir(parents=True, exist_ok=True)

    pdf_basename = pdf.name
    stem = pdf.stem

    slide_desc_path = project_dir / "slide_description.json"
    premise_path = project_dir / "premise.json"
    arc_path = project_dir / "arc.json"
    narr_path = project_dir / "slide_description_narration.json"
    # HW: final video basename matches PDF (e.g. Lecture_17_AI_screenplays.pdf -> .mp4); place next to PDF at repo root.
    out_mp4 = root / f"{stem}.mp4"

    # 3) Rasterize (re-run if PNG count does not match expected page count)
    full_pages = pdf_page_count(pdf)
    expected_pages = min(full_pages, args.max_slides) if args.max_slides is not None else full_pages
    if args.max_slides is not None and expected_pages < full_pages:
        print(f"Using first {expected_pages} of {full_pages} PDF pages (max-slides).")
    slide_paths = sorted(slide_images.glob("slide_*.png")) if slide_images.is_dir() else []
    if len(slide_paths) != expected_pages:
        print(f"Rasterizing PDF to {slide_images} ({expected_pages} pages) ...")
        max_pages = expected_pages if args.max_slides is not None else None
        slide_paths = rasterize_pdf(pdf, slide_images, max_pages=max_pages)
    else:
        print(f"Using existing {len(slide_paths)} slide PNGs in {slide_images}.")

    # 4) Slide descriptions
    if not slide_desc_path.is_file():
        print("Running slide description agent (chained)...")
        run_slide_descriptions(
            pdf_basename=pdf_basename,
            project_id=project_id,
            slide_paths=slide_paths,
            out_json=slide_desc_path,
            background_context=background_text or None,
        )
    else:
        print(f"Using existing {slide_desc_path.name}.")

    sdoc = SlideDescriptionDocument.model_validate_json(slide_desc_path.read_text(encoding="utf-8"))
    if len(sdoc.slides) != len(slide_paths):
        raise SystemExit(
            f"slide_description.json has {len(sdoc.slides)} slides but found {len(slide_paths)} PNGs; "
            "delete slide_description.json or fix slide_images/ to match the PDF, then re-run."
        )

    # 5) Premise
    if not premise_path.is_file():
        print("Running premise agent...")
        run_premise_agent(slide_desc_path, premise_path, background_context=background_text or None)
    else:
        print(f"Using existing {premise_path.name}.")

    # 6) Arc
    if not arc_path.is_file():
        print("Running arc agent...")
        run_arc_agent(
            premise_path,
            slide_desc_path,
            arc_path,
            background_context=background_text or None,
        )
    else:
        print(f"Using existing {arc_path.name}.")

    # 7) Narration (reads style.json, premise.json, arc.json, slide_description.json from disk per HW spec)
    if not narr_path.is_file():
        print("Running narration agent...")
        run_narration_agent(
            style_json_path=style_out,
            premise_json_path=premise_path,
            arc_json_path=arc_path,
            slide_description_json_path=slide_desc_path,
            slide_doc=sdoc,
            slide_images_dir=slide_images,
            out_json=narr_path,
            background_context=background_text or None,
        )
    else:
        print(f"Using existing {narr_path.name}.")

    if args.skip_tts:
        print("Skipping TTS (--skip-tts). Done.")
        return

    # 8) TTS
    mp3s = sorted(audio_dir.glob("slide_*.mp3"))
    if len(mp3s) != len(slide_paths):
        print("Synthesizing audio per slide...")
        if args.tts_cast is not None:
            cast_path = (root / args.tts_cast).resolve() if not args.tts_cast.is_absolute() else args.tts_cast
            if not cast_path.is_file():
                raise SystemExit(f"TTS cast config not found: {cast_path}")
            synthesize_slide_audios_with_cast(
                narr_path,
                audio_dir,
                cast_path,
                style_json_path=style_out,
            )
        else:
            synthesize_slide_audios(narr_path, audio_dir, style_json_path=style_out)
    else:
        print(f"Using existing {len(mp3s)} MP3 files in {audio_dir}.")

    if args.skip_video:
        print("Skipping video assembly (--skip-video). Done.")
        return

    # 9) Video
    if not out_mp4.is_file():
        print("Muxing segments and concatenating with ffmpeg...")
        build_lecture_video(
            slide_images_dir=slide_images,
            audio_dir=audio_dir,
            output_mp4=out_mp4,
            slide_count=len(slide_paths),
        )
    else:
        print(f"Using existing {out_mp4.name}.")

    print(f"Finished. Video: {out_mp4}")


if __name__ == "__main__":
    main()
