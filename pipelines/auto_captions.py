#!/usr/bin/env python3
"""Cross-platform whisper.cpp captioning + Cutline subtitle-lint pipeline."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Extract SRT captions with whisper-cli and lint via cutline.py")
    p.add_argument("input", help="Input video/audio file")
    p.add_argument("--out-srt", default="", help="Output .srt path (defaults to <input>.srt)")
    p.add_argument("--model", default="", help="Path to whisper.cpp ggml model .bin")
    p.add_argument("--burn-out", default="", help="Optional output MP4 with burned-in subtitles")
    args = p.parse_args(argv)

    inp = Path(args.input)
    if not inp.is_file():
        print(f"Input not found: {inp}", file=sys.stderr)
        return 1

    srt_path = Path(args.out_srt) if args.out_srt else inp.with_suffix(".srt")
    whisper_bin = shutil.which("whisper-cli")
    if not whisper_bin:
        print("whisper-cli not found on PATH. Build https://github.com/ggml-org/whisper.cpp", file=sys.stderr)
        return 1

    cmd = [whisper_bin, "-f", str(inp), "-osrt", "-of", str(srt_path.with_suffix(""))]
    if args.model:
        cmd.extend(["-m", args.model])
    rc = subprocess.run(cmd).returncode
    if rc != 0:
        return rc

    cutline_py = Path(__file__).resolve().parents[1] / "cutline.py"
    lint_rc = subprocess.run([sys.executable, str(cutline_py), "subtitle-lint", str(srt_path)]).returncode
    if lint_rc != 0:
        return lint_rc

    if args.burn_out and shutil.which("ffmpeg"):
        esc = str(srt_path).replace("\\", "/").replace(":", "\\:")
        return subprocess.run(["ffmpeg", "-y", "-i", str(inp), "-vf", f"subtitles='{esc}'", "-c:a", "copy", args.burn_out]).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
