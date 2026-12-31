#!/usr/bin/env python3
"""Generate an FFmpeg visual contact sheet grid for frame QA."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Generate a frame contact sheet JPG from an MP4")
    p.add_argument("input", help="Input video file")
    p.add_argument("output", help="Output contact sheet image (.jpg/.png)")
    p.add_argument("--cols", type=int, default=4)
    p.add_argument("--rows", type=int, default=3)
    p.add_argument("--width", type=int, default=480)
    args = p.parse_args(argv)

    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg not found on PATH.", file=sys.stderr)
        return 1
    inp = Path(args.input)
    if not inp.is_file():
        print(f"Input not found: {inp}", file=sys.stderr)
        return 1
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    vf = f"fps=1,scale={args.width}:-1,tile={args.cols}x{args.rows}"
    return subprocess.run(["ffmpeg", "-y", "-i", str(inp), "-frames:v", "1", "-vf", vf, str(out)]).returncode


if __name__ == "__main__":
    sys.exit(main())
