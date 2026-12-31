#!/usr/bin/env python3
"""Cross-platform FFmpeg social mastering pipeline + optional Cutline film-gate."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Master MP4 to 60fps yuv420p H.264 with -14 LUFS loudnorm")
    p.add_argument("input", help="Input raw video path")
    p.add_argument("output", help="Output mastered MP4 path")
    p.add_argument("--aspect", choices=["keep", "16:9", "9:16"], default="keep")
    p.add_argument("--gate", action="store_true", help="Run cutline.py film-gate --qc after mastering")
    args = p.parse_args(argv)

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: ffmpeg and ffprobe must be installed on PATH.", file=sys.stderr)
        return 1

    inp = Path(args.input)
    out = Path(args.output)
    if not inp.is_file():
        print(f"Input not found: {inp}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)

    vf = "fps=60,format=yuv420p"
    if args.aspect == "16:9":
        vf = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=60,format=yuv420p"
    elif args.aspect == "9:16":
        vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=60,format=yuv420p"

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(inp)],
        capture_output=True, text=True,
    )
    has_audio = bool(probe.stdout.strip())

    cmd = ["ffmpeg", "-y", "-i", str(inp), "-vf", vf]
    if has_audio:
        cmd.extend(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"])
    else:
        cmd.append("-an")
    cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)])

    rc = subprocess.run(cmd).returncode
    if rc != 0:
        return rc
    print(f"Mastered -> {out}")

    if args.gate:
        cutline_py = Path(__file__).resolve().parents[1] / "cutline.py"
        return subprocess.run([sys.executable, str(cutline_py), "film-gate", str(out), "--qc"]).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
