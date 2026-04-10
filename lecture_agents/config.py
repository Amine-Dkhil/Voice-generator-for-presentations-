"""Paths, env loading, shared Gemini / pydantic-ai model resolution."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from awesome_o.model_settings import resolve_default_model


def repo_root() -> Path:
    """Directory containing requirements.txt (cwd when running run_lecture_pipeline.py)."""
    return Path.cwd()


def load_env() -> None:
    # override=True: a stale GEMINI_API_KEY in the shell/system env must not beat the repo .env file.
    load_dotenv(repo_root() / ".env", override=True)
    # Some setups use REACT_APP_GEMINI_API_KEY; Google SDKs expect GEMINI_API_KEY / GOOGLE_API_KEY.
    if not os.environ.get("GEMINI_API_KEY") and not os.environ.get("GOOGLE_API_KEY"):
        react = os.environ.get("REACT_APP_GEMINI_API_KEY", "").strip()
        if react:
            os.environ["GEMINI_API_KEY"] = react


def gemini_api_key() -> str:
    load_env()
    key = (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or os.environ.get("REACT_APP_GEMINI_API_KEY")
        or ""
    ).strip()
    if not key:
        raise RuntimeError(
            "Set GEMINI_API_KEY or GOOGLE_API_KEY in a .env file at the repo root (see .env.example)."
        )
    return key


def pydantic_ai_model_id() -> str:
    """Model id for pydantic-ai Agent (vision + structured JSON)."""
    return resolve_default_model()
