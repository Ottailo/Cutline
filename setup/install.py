#!/usr/bin/env python3
"""Cutline Studio — Cross-platform environment checker & profile installer."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

PROFILES = {
    "core": {
        "hardware": "CPU",
        "license_tier": "commercial-safe",
        "description": "HyperFrames skills, Remotion CLI readiness, FFmpeg/FFprobe & Python/Node checks",
    },
    "motion": {
        "hardware": "CPU",
        "license_tier": "commercial-safe (MIT)",
        "description": "ManimCE and MoviePy Python packages + Motion Canvas quickstart",
    },
    "editing": {
        "hardware": "CPU",
        "license_tier": "Unlicense / MIT / external GPL GUI",
        "description": "yt-dlp + whisper.cpp / OpenCut / LosslessCut setup notes",
    },
    "audio": {
        "hardware": "CPU / GPU optional",
        "license_tier": "MIT (Demucs fork) + restricted TTS/music notes",
        "description": "Maintained Demucs stem separation + Tone.js & license notes",
    },
    "ai-video": {
        "hardware": "CPU (rembg) / NVIDIA CUDA (ComfyUI, Wan2.2)",
        "license_tier": "MIT / Apache-2.0 / external GPL-3.0",
        "description": "rembg background removal + CUDA-gated ComfyUI & Wan2.2 notes",
    },
}


def _check_bin(name: str, hint: str) -> dict:
    path = shutil.which(name)
    return {"name": name, "present": bool(path), "path": path or "", "hint": hint}


def _check_py_pkg(mod: str) -> dict:
    spec = importlib.util.find_spec(mod)
    return {"name": mod, "installed": spec is not None}


def run_check(as_json: bool = False) -> int:
    binaries = [
        _check_bin("git", "Install Git"),
        _check_bin("python", "Python 3.10+ required"),
        _check_bin("node", "Node.js 22+ recommended for HyperFrames & Remotion"),
        _check_bin("npx", "Bundled with Node.js"),
        _check_bin("uv", "Install uv for fast Python installs"),
        _check_bin("ffmpeg", "Install FFmpeg for mastering & film-gate"),
        _check_bin("ffprobe", "Bundled with FFmpeg"),
        _check_bin("yt-dlp", "pip install yt-dlp"),
        _check_bin("whisper-cli", "Build from ggml-org/whisper.cpp"),
        _check_bin("nvidia-smi", "Optional NVIDIA CUDA GPU for Wan2.2 / ComfyUI"),
    ]
    packages = [_check_py_pkg(m) for m in ("manim", "moviepy", "rembg", "demucs")]
    report = {
        "studio": "Cutline",
        "platform": sys.platform,
        "binaries": binaries,
        "python_packages": packages,
        "profiles": list(PROFILES.keys()),
    }
    if as_json:
        print(json.dumps(report, indent=2))
        return 0

    print("Cutline Studio Environment Check:")
    for b in binaries:
        tag = "OK  " if b["present"] else "MISS"
        detail = b["path"] if b["present"] else b["hint"]
        print(f"  [{tag}] {b['name']:<12} {detail}")
    print("Python Packages (optional profiles):")
    for p in packages:
        tag = "OK  " if p["installed"] else "MISS"
        print(f"  [{tag}] {p['name']}")
    print("Run 'python setup/install.py core --dry-run' to preview core setup.")
    return 0


def _run_cmd(cmd: list[str], dry_run: bool) -> int:
    print("  $", " ".join(cmd))
    if dry_run:
        return 0
    return subprocess.run(cmd).returncode


def _pip_install(pkgs: list[str], dry_run: bool) -> int:
    if shutil.which("uv"):
        return _run_cmd(["uv", "pip", "install", *pkgs], dry_run)
    return _run_cmd([sys.executable, "-m", "pip", "install", *pkgs], dry_run)


def install_profile(profile: str, dry_run: bool = False) -> int:
    if profile == "all":
        for p in ("core", "motion", "editing", "audio", "ai-video"):
            rc = install_profile(p, dry_run=dry_run)
            if rc != 0:
                return rc
        return 0

    if profile not in PROFILES:
        print(f"Unknown profile: {profile}", file=sys.stderr)
        return 1

    print(f"\n[Cutline] Profile: {profile} ({PROFILES[profile]['hardware']})")
    if profile == "core":
        if shutil.which("npx"):
            _run_cmd(["npx", "--yes", "hyperframes", "skills", "update"], dry_run)
        else:
            print("  ! npx not found — install Node.js 22+ for HyperFrames & Remotion.")
        if not shutil.which("ffmpeg"):
            print("  ! ffmpeg missing — install FFmpeg before running master_video.py / film-gate.")
        print("  i Remotion projects can be scaffolded anytime with: npx create-video@latest")
        return 0

    if profile == "motion":
        _pip_install(["manim", "moviepy"], dry_run)
        print("  i Motion Canvas projects: npm init @motion-canvas@latest")
        return 0

    if profile == "editing":
        _pip_install(["yt-dlp"], dry_run)
        print("  i whisper.cpp (MIT): build from https://github.com/ggml-org/whisper.cpp")
        print("  i LosslessCut (GPL-2.0 external GUI): https://github.com/mifi/lossless-cut")
        return 0

    if profile == "audio":
        _pip_install(["git+https://github.com/adefossez/demucs"], dry_run)
        print("  i Tone.js (MIT) runs directly in templates/tonejs/score.html.")
        print("  ! AudioCraft pretrained weights are CC-BY-NC-4.0 (non-commercial).")
        return 0

    if profile == "ai-video":
        _pip_install(["rembg[cli]", "pillow"], dry_run)
        if not shutil.which("nvidia-smi"):
            print("  ! No NVIDIA GPU detected; skipping CUDA notes for ComfyUI (GPL-3.0) & Wan2.2 (Apache-2.0).")
        else:
            print("  i CUDA detected. Clone ComfyUI (GPL-3.0 external) or Wan2.2 (Apache-2.0) outside this repo.")
        return 0
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Cutline Studio cross-platform environment checker & installer")
    p.add_argument("profile", nargs="?", help=f"Profile to install ({', '.join(PROFILES)}, all)")
    p.add_argument("--check", action="store_true", help="Inspect installed binaries and optional Python packages")
    p.add_argument("--json", action="store_true", help="Emit JSON output (with --check)")
    p.add_argument("--dry-run", action="store_true", help="Print install commands without executing")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.check:
        return run_check(as_json=args.json)
    if args.profile:
        return install_profile(args.profile, dry_run=args.dry_run)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
