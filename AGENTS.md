# AGENTS.md — Cutline Motion, Video & Audio Studio

You are working inside **Cutline**, a cross-platform motion graphics, video editing, captioning, audio mastering, and deterministic verification studio.

## Golden Rules

1. **Start with the Core 3.** Default to **HyperFrames + Remotion + FFmpeg** (`python setup/install.py core`). Only install heavier engines (`manim`, `rembg`, `whisper.cpp`, `Wan2.2`) when the brief requires them.
2. **Never vendor upstream repositories.** Upstream tools are installed from official registries or runtimes via `setup/install.py`.
3. **Check licenses before commercial delivery.** `core` is commercial-safe. Flag restricted/non-commercial tools (`AudioCraft` weights CC-BY-NC-4.0, `Fish Speech` revenue cap, `Remotion` >3-person company tier) and keep GPL tools (`ComfyUI`, `LosslessCut`) external via CLI/API.
4. **Keep media out of git.** Put renders, model weights, and scratch assets in `renders/` or `media/` (gitignored).
5. **Run deterministic gates before claiming done.** Never deliver an unverified storyboard, non-deterministic render code, or unmastered MP4.

## Task-to-Tool Routing

| What you need | Primary Tool(s) | Skill |
| --- | --- | --- |
| HTML/CSS launch film, UI showcase, kinetic type | **HyperFrames** (`templates/hyperframes/`) | `skills/motion-graphics/SKILL.md` |
| Single-file browser cinema (GSAP timeline) | **GSAP** (`templates/browser-cinema/`) | `skills/motion-graphics/SKILL.md` |
| Math diagrams & algorithmic explainers | **ManimCE** (`templates/manim/`) | `skills/motion-graphics/SKILL.md` |
| Procedural Web Audio synth & BPM score | **Tone.js** (`templates/tonejs/`) | `skills/captions-and-audio/SKILL.md` |
| Social mastering (`16:9` / `9:16`, `-14 LUFS`, 60fps) | **FFmpeg** + `pipelines/master_video.py` | `skills/editing-and-mastering/SKILL.md` |
| Word-level captions & subtitle QA | **whisper.cpp** + `pipelines/auto_captions.py` | `skills/captions-and-audio/SKILL.md` |
| Visual frame inspection | `pipelines/contact_sheet.py` | `skills/editing-and-mastering/SKILL.md` |
| Storyboard, script, clock, LUFS & timeline gates | `cutline.py` | `skills/deterministic-gates/SKILL.md` |

## Delivery & Deterministic Gate Checklist

1. `python setup/install.py --check`
2. `python cutline.py lint-storyboard <storyboard.md>`
3. `python cutline.py clock-check <src_dir>`
4. `python pipelines/master_video.py <raw.mp4> <final.mp4> --gate`
5. `python pipelines/contact_sheet.py <final.mp4> renders/contact_sheet.jpg`
