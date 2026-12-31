<p align="center">
  <img src="assets/banner.svg" alt="Cutline Motion Studio Banner" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-2.0.0-f43f5e?style=flat-square" alt="Version 2.0.0" />
  <img src="https://img.shields.io/badge/tier-build--studio-fb7185?style=flat-square" alt="Build Studio" />
  <img src="https://img.shields.io/badge/license-MIT-10b981?style=flat-square" alt="MIT License" />
</p>

# Cutline

**Stop shipping AI-generated videos that clip, drift off-beat, or blow out speakers.**

Instead of vendoring gigabytes of conflicting Python and Node video repos, **Cutline** gives your coding agent (Antigravity, Claude Code, Codex, Cursor) one clean control plane: curated engines (`HyperFrames`, `Remotion`, `ManimCE`, `GSAP`, `Tone.js`, `FFmpeg`, `whisper.cpp`), runnable starters, cross-platform pipelines, and deterministic gates that catch bad pacing, `Math.random()` render bugs, and broken LUFS mixes before you ever upload.

```mermaid
flowchart LR
  S[Storyboard + Script] -->|lint-storyboard / script-gate| B[Build in templates/]
  B -->|clock-check| R[Render raw.mp4]
  R -->|master_video.py --gate| M[60fps -14 LUFS final.mp4]
  M -->|contact_sheet.py| QA[Visual QA]
```

## Quickstart (Start With the Core 3)

You do not need all tools at once. Start with **HyperFrames + Remotion + FFmpeg** on CPU:

```bash
git clone https://github.com/Ottailo/Cutline.git
cd Cutline
python setup/install.py --check
python setup/install.py core
```

## Install Profiles

| Profile | What it configures / installs | Hardware |
| --- | --- | --- |
| `core` | HyperFrames skills, Remotion CLI readiness, FFmpeg/FFprobe check | CPU |
| `motion` | ManimCE, MoviePy, Motion Canvas quickstart | CPU |
| `editing` | `yt-dlp` + `whisper.cpp`, OpenCut & LosslessCut notes | CPU |
| `audio` | Maintained Demucs (`adefossez/demucs`), Tone.js & license notes | CPU / GPU optional |
| `ai-video` | `rembg` + CUDA-gated ComfyUI & Wan2.2 notes | CPU / NVIDIA GPU |

## Deterministic Gates (`cutline.py`)

* `lint-storyboard`: Checks shot durations, beat pacing, and audio-first SFX cues.
* `script-gate`: Verifies 3-part hook alignment (visual + text + spoken) and concrete example continuity.
* `beat-sync` / `beat-grid`: Aligns cuts to BPM bars and catches missing re-hooks on longer edits.
* `clock-check`: Scans render code for `Math.random()`, `Date.now()`, and `setInterval`.
* `film-gate`: Runs `ffmpeg` decode integrity, EBU R128 `-14 LUFS` loudness checks, and `--qc` black/silence detection.
* `timeline-check` / `subtitle-lint`: Validates `120,000` ticks/sec `MediaTime` timelines and `.srt`/`.vtt` cues.

## Works Anywhere

Clone Cutline into `~/Downloads/Cutline`, a project subfolder, or `studios/Cutline` — all paths, templates, and pipelines resolve relative to the repo root.

## Tests

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```
