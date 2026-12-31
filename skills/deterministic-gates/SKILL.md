---
name: deterministic-gates
description: Enforce storyboard pacing, 3-part hook alignment, single-clock determinism, timeline tick snapping, and FFmpeg EBU R128 film gates with cutline.py.
---

# Deterministic Gates Skill

Run before marking any video or audio deliverable complete:

```bash
python cutline.py lint-storyboard templates/storyboard/storyboard.md
python cutline.py script-gate <script.json>
python cutline.py beat-grid --bpm 120 --duration 30
python cutline.py clock-check <src_dir>
python cutline.py timeline-check <timeline.json>
python cutline.py subtitle-lint <subtitles.srt>
python cutline.py film-gate <final.mp4> --target-lufs -14.0 --qc
```
