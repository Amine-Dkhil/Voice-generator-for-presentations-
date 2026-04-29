#!/usr/bin/env python3
"""
Create ElevenLabs Instant Voice Clones from local audio and print voice IDs for voice_cast.json.

Requires: pip install elevenlabs python-dotenv
Env: ELEVENLABS_API_KEY in .env

Usage:
  python elevenlabs_clone_samples.py kenza:./samples/kenza.mp3 amine:./samples/amine.mp3
  python elevenlabs_clone_samples.py anna:./a.wav,./b.mp3
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Register ElevenLabs IVC voices. Each arg is SPEAKER:file1[,file2,...]"
    )
    parser.add_argument(
        "voices",
        nargs="+",
        metavar="SPEAKER:FILE[,FILE...]",
        help="e.g. kenza:./kenza.mp3  or  anna:./a.wav,./b.mp3",
    )
    args = parser.parse_args()

    try:
        from dotenv import load_dotenv
        from elevenlabs import ElevenLabs
    except ImportError as e:
        print("Install: pip install elevenlabs python-dotenv", file=sys.stderr)
        raise SystemExit(1) from e

    load_dotenv()
    client = ElevenLabs()

    speakers: dict[str, str] = {}
    for item in args.voices:
        if ":" not in item:
            raise SystemExit(f"Bad token {item!r}; use SPEAKER:file or SPEAKER:f1,f2")
        sid, files_csv = item.split(":", 1)
        sid = sid.strip()
        paths = [Path(p.strip()) for p in files_csv.split(",") if p.strip()]
        if not sid or not paths:
            raise SystemExit(f"Invalid pair {item!r}")
        for p in paths:
            if not p.is_file():
                raise SystemExit(f"Missing audio file: {p}")
        voice = client.voices.ivc.create(
            name=sid,
            files=[str(p) for p in paths],
        )
        speakers[sid] = voice.voice_id
        print(f"# {sid}: voice_id = {voice.voice_id}", file=sys.stderr)

    print("\nPaste under voice_cast.json \"speakers\":")
    print(json.dumps({k: {"elevenlabs_voice_id": v} for k, v in speakers.items()}, indent=2))


if __name__ == "__main__":
    main()
