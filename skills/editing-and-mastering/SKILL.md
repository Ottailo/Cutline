---
name: editing-and-mastering
description: Master, crop (16:9 or 9:16), normalize loudness (-14 LUFS), and generate visual contact sheets with FFmpeg and Cutline pipelines.
---

# Editing & Mastering Skill

## Workflow
1. Master raw renders to social-ready 60fps H.264 (`yuv420p`, `+faststart`, `-14 LUFS`):
   ```bash
   python pipelines/master_video.py renders/raw.mp4 renders/final.mp4 --aspect 16:9 --gate
   ```
2. Generate a visual contact sheet to inspect framing, typography, and transitions before delivery:
   ```bash
   python pipelines/contact_sheet.py renders/final.mp4 renders/contact_sheet.jpg --cols 4 --rows 3
   ```
3. For zero-loss trimming or interactive timeline edits, use external **LosslessCut** (GPL-2.0 GUI) or **OpenCut**.
