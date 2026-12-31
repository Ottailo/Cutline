# Cutline

Motion graphics, video editing, captioning, and audio mastering studio — wired with deterministic verification gates (`cutline.py`).

## Quickstart (Start With Core 3)

```bash
python setup/install.py --check
python setup/install.py core
```

## Install Profiles

| Profile | What it configures / installs | Hardware |
| --- | --- | --- |
| `core` | HyperFrames skills, Remotion check, FFmpeg/FFprobe check | CPU |
| `motion` | ManimCE, MoviePy, Motion Canvas quickstart | CPU |
| `editing` | `yt-dlp` + `whisper.cpp`, OpenCut & LosslessCut notes | CPU |
| `audio` | Maintained Demucs (`adefossez/demucs`), Tone.js & license notes | CPU / GPU optional |
| `ai-video` | `rembg` + CUDA-gated ComfyUI & Wan2.2 notes | CPU / NVIDIA GPU |
| `all` | Runs `core`, `motion`, `editing`, `audio`, `ai-video` | CPU + GPU |

## Architecture

```text
Cutline/
├── AGENTS.md / CLAUDE.md       # Agent task routing & delivery gates
├── docs/TOOLS.md               # Curated OSS video/motion/audio stack
├── THIRD_PARTY_NOTICES.md      # License & commercial-use boundaries
├── skills/                     # 4 modular agent skills
├── setup/install.py            # Cross-platform checker & profile installer
├── templates/                  # HyperFrames, Browser Cinema, Manim, Tone.js, Storyboard
├── pipelines/                  # master_video.py, auto_captions.py, contact_sheet.py
└── cutline.py                  # Deterministic verification CLI
```

## Deterministic Gates

* `lint-storyboard`: Validates shot durations, beat pacing, and scene-to-audio alignment.
* `script-gate`: Checks 3-part hook alignment, concrete example continuity, and text-dominant runtime limits.
* `beat-sync` / `beat-grid`: Verifies cuts land on BPM bar grids and long videos include periodic re-hooks.
* `clock-check`: Scans render code for `Math.random()`, `Date.now()`, and `setInterval`.
* `film-gate`: Runs `ffmpeg` decode integrity, `ebur128` loudness/LRA checks, and `--qc` (`blackdetect` + `silencedetect`).
* `timeline-check` / `subtitle-lint`: Validates `120,000` ticks/sec `MediaTime` timelines and `.srt`/`.vtt` cues.

## Tests

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```
