# Cutline

Deterministic video, storyboard, beat-timing, and audio-mix verification CLI.

## What It Does

* `lint-storyboard`: Validates shot durations, beat pacing, and scene-to-audio alignment before rendering.
* `script-gate`: Checks opening hook alignment across visual, on-screen text, and spoken script, plus concrete example continuity and text-heavy runtime limits.
* `beat-sync`: Verifies cuts land on BPM bar grids, entry/exit curves stay asymmetric, and long videos include periodic re-hooks.
* `clock-check`: Scans render code for non-deterministic calls (`Math.random()`, `Date.now()`, `setInterval`) that break frame-accurate offline renders.
* `film-gate`: Runs `ffmpeg` decode integrity, `ebur128` loudness/LRA checks, and optional `--qc` (`blackdetect` + `silencedetect`) on rendered MP4 files.
* `timeline-check`: Validates multi-track timeline JSON using `120,000` ticks/sec `MediaTime` for overlaps, main-track gaps, and frame-grid snapping.
* `subtitle-lint`: Lints `.srt`/`.vtt` subtitles for overlapping cues, inverted timestamps, and line length.

## Usage

```bash
python cutline.py lint-storyboard ./storyboard.md
python cutline.py script-gate ./storyboard.md --script ./script.txt
python cutline.py clock-check ./src/
python cutline.py film-gate ./out/final.mp4
```

## Tests

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```
