# Awesome-O

This repository includes two things: (1) a **lecture video pipeline** (PDF slides → narrated MP4) and (2) the original **Awesome-O screenplay pipeline** (premise → scenes). Use the section that matches your assignment.

---

## Lecture pipeline (PDF → `style.json` → agents → TTS → MP4)

Implements the homework pipeline in order: **transcript → `style.json` (repo root)** → **`projects/project_YYYYMMDD_HHMMSS/`** → **rasterized PNGs** → **`slide_description.json`** (chained) → **`premise.json`** → **`arc.json`** → **`slide_description_narration.json`** → **`audio/slide_NNN.mp3`** → **`<PDF stem>.mp4` at the repo root** (same basename as the PDF, e.g. `Lecture_17_AI_screenplays.pdf` → `Lecture_17_AI_screenplays.mp4` next to the deck). The narration step re-reads `style.json`, `premise.json`, `arc.json`, and `slide_description.json` from disk **on every slide** so each model call matches the assignment inputs.

### Requirements

- **Python 3.11+**
- **`GEMINI_API_KEY`** (or `GOOGLE_API_KEY`) in a **`.env`** file at the repo root (see `.env.example`).
- **`ffmpeg`** on your `PATH` (`ffmpeg -version` should work). Required for video assembly and, if needed, MP3 encoding from raw TTS bytes.
- **Network**: Gemini API for agents and TTS.

### Install

From the **repo root** (folder containing `requirements.txt`):

```bash
pip install -r requirements.txt
```

### Repo layout (lecture)

| Path | Role |
|------|------|
| `Lecture_17_AI_screenplays.pdf` | Required slide deck for the assignment (repo root; graders run the default command). |
| `Lecture_11_RAG.pdf` | Optional extra deck; run with `--pdf Lecture_11_RAG.pdf` (and a matching `--transcript` if you want style aligned to that lecture). |
| `Transcript.txt` | Instructor transcript for `style.json` (default `--transcript` input). |
| `run_lecture_pipeline.py` | Entrypoint. |
| `lecture_agents/` | Style, slide, premise, arc, narration agents; PDF rasterize; TTS; ffmpeg helpers. |
| `style.json` | Generated at repo root from the transcript (informs narration). |
| `projects/project_YYYYMMDD_HHMMSS/` | Per run: `premise.json`, `arc.json`, `slide_description.json`, `slide_description_narration.json`, `slide_images/`, `audio/`. |
| `<same name as PDF>.mp4` | Written at **repo root** (not inside `projects/`), basename matches the PDF. |

Do **not** commit generated PNG, MP3, or MP4 files; they are listed in `.gitignore`. Committing **JSON** outputs from a run is fine for grading.

### Run

From the repo root:

```bash
python run_lecture_pipeline.py
```

Defaults: `--pdf Lecture_17_AI_screenplays.pdf`, `--transcript Transcript.txt`. The style profile is always written to **`style.json` at the repo root** (assignment layout). For another PDF in the repo root, pass e.g. `--pdf Lecture_11_RAG.pdf`; **`style.json` should reflect the transcript you pass** so the narration matches the instructor’s voice for that run.

Useful flags:

| Flag | Meaning |
|------|--------|
| `--force-style` | Regenerate `style.json` even if it exists. |
| `--project projects/project_YYYYMMDD_HHMMSS` | Resume an existing project (skips steps whose outputs already exist). |
| `--skip-tts` | **Dev only:** stop after JSON (skips TTS and video; not the full homework pipeline). |
| `--skip-video` | **Dev only:** skip final concat if MP3s already exist. |

Optional env vars (see `.env.example`): `AWESOME_O_MODEL` (pydantic-ai vision/text), `GEMINI_TTS_MODEL`, `GEMINI_TTS_VOICE` (Gemini preview TTS).

**Slide timing:** Each slide’s video length is set from the MP3 duration (`ffprobe`) with a small tail trim so the still does not sit on screen after the speech ends. Override the trim with **`LECTURE_VIDEO_TRIM_END_SEC`** (default `0.06` seconds). If probing or audio copy fails, the pipeline falls back to AAC encoding with `-shortest`.

---

## Awesome-O (screenplay pipeline)

Classroom-scale **screenplay pipeline**: chat agents and batch scripts build **premise → arc → sequences → scenes**, with optional **dialogue repair** and a **rewrite** pass. Outputs are JSON files under a project folder (e.g. `projects/midnight_run_20260401_221032/` — slug from a Gemini-chosen title plus UTC timestamp).

### Requirements (screenplay)

- **Python 3.11+**
- **Google Gemini** API access (default model: `gemini-2.5-flash` via pydantic-ai)

### Environment (`.env`)

Put a **`.env`** file in the **repo root** (next to `requirements.txt`). It is loaded automatically (`python-dotenv`).

| Variable | Notes |
|----------|--------|
| **`GEMINI_API_KEY`** | Primary; use your key from Google AI Studio / Gemini API. |
| **`GOOGLE_API_KEY`** | Alternative name; either works with the Google provider. |
| **`AWESOME_O_MODEL`** | Optional override, e.g. `google-gla:gemini-2.5-flash`. |

Copy **`.env.example`** → `.env` and paste your key. Do not commit `.env`.

### Install (repo root)

Open a terminal in the **repo root** (the folder that contains `requirements.txt` and `awesome_o/`). Install dependencies:

```bash
pip install -r requirements.txt
```

Keep running the `run_*.py` scripts from that same root so `import awesome_o` resolves and paths like `projects\…` work.

### Agentic flow

```text
premise.json  →  arc.json  →  sequence.json  →  scenes.json
     ↑              ↑              ↑                 ↑
  chat CLI     chat CLI      batch (+opt.      batch (+opt.
  /generate    /draft …       adaptive plan)    scene_plan)
```

Optional afterward (same project folder):

1. **`run_fix_scene_dialogue.py`** — Merge mis-typed dialogue in `scenes.json` (deterministic; add `--llm` if needed).
2. **`run_scenes_rewrite.py`** — New file **`scenes_rewrite.json`**: polish using premise + arc + `sequence.json` + prior scenes in the same sequence (and a tail from the previous sequence). Original `scenes.json` is left unchanged.

### How to run (screenplay)

From the **repo root**, run **`python run_….py …`**. Each runner forwards **`sys.argv[1:]`** into **`argparse`** inside `awesome_o.cli.*` (use **`python run_….py --help`** for flags).

**Windows:** If double-clicking `.py` opens an editor, run from a terminal: **`python run_….py`**.

| Step | Runner | What it does |
|------|--------|----------------|
| 1. Premise | `python run_premise_agent.py` | Chat; `/generate` asks Gemini for a movie-style title, then writes `projects/<title_slug>_<UTC_datetime>/premise.json`. |
| 2. Arc | `python run_arc_agent.py --project projects\<id>` | Chat; `/draft`, `/edit`, `/show`, `/target`, `/runtime` → `arc.json`. |
| 3. Sequences | `python run_sequence_agent.py --project projects\<id>` | Writes `sequence.json` (default 8 rows; resumes if the file exists). |
| 4. Scenes | `python run_scenes_agent.py --project projects\<id>` | Writes `scenes.json` (`--per-sequence` or adaptive plan). |
| 5. Fix dialogue | `python run_fix_scene_dialogue.py --project projects\<id>` | Fixes `scenes.json` in place; optional `--llm`. |
| 6. Rewrite | `python run_scenes_rewrite.py --project projects\<id>` | Writes **`scenes_rewrite.json`**. |

### Package layout (`awesome_o/`)

| Path | Role |
|------|------|
| `models/` | Pydantic types for `premise.json`, `arc.json`, `sequence.json`, `scenes.json`, `scene_plan.json`, etc. |
| `cli/` | Entry points: premise, arc, sequence, scenes, fix_scene_dialogue, scenes_rewrite |
| `persona.py` | System prompts (Awesome-O voice + structured agents) |
| `model_settings.py` | `.env` + default Gemini model id |
| `scene_dialogue_normalize.py` | Rule-based cue+line → `dialogue` merge |

### Sample data (optional)

- **`projects/terminator_2_20260401_151738/`** — Example JSON from *Terminator 2* (large `scenes.json`). Not produced by the Awesome-O agents; useful as a shape reference.

---

## License / course use

Built for MGT575 / class demos; adjust as needed for your syllabus.
