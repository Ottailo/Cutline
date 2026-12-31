---
name: captions-and-audio
description: Generate word-level captions with whisper.cpp, lint SRT/VTT files, and synthesize BPM-locked Web Audio scores with Tone.js.
---

# Captions & Audio Skill

## Captions Workflow
1. Extract and lint subtitles (and optionally burn them in):
   ```bash
   python pipelines/auto_captions.py renders/final.mp4 --out-srt renders/final.srt
   python cutline.py subtitle-lint renders/final.srt
   ```

## Audio & Score Workflow
1. Use `templates/tonejs/score.html` for commercial-safe procedural synth scores locked to BPM.
2. Split stems with maintained Demucs (`adefossez/demucs`) when isolating vocals/percussion.
3. Keep `AudioCraft` pretrained weights (CC-BY-NC-4.0) out of commercial deliveries.
4. Confirm final mix loudness (`-14 LUFS`) via `python cutline.py film-gate renders/final.mp4 --qc`.
