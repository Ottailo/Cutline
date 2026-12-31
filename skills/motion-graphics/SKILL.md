---
name: motion-graphics
description: Produce deterministic 60fps launch films, kinetic typography, browser cinema, and math explainers using HyperFrames, Remotion, GSAP, ManimCE, or Motion Canvas.
---

# Motion Graphics Skill

## Engine Selection
- **HyperFrames** (`templates/hyperframes/`): Default HTML/CSS/JS-to-MP4 engine for launch films, UI demos, and kinetic typography.
- **Browser Cinema (GSAP)** (`templates/browser-cinema/`): Single-file `index.html` with a single paused master timeline (`window.OPENER = { tl, DURATION }`).
- **ManimCE** (`templates/manim/`): Math equations, geometry proofs, and algorithmic explainers.
- **Remotion / Motion Canvas**: Data-driven React batch renders (`npx create-video@latest`) or vector timeline animations.

## Determinism & Craft Rules
1. Lock a storyboard first (`templates/storyboard/storyboard.md`) and validate with `python cutline.py lint-storyboard`.
2. Derive every visual transform from explicit time `t` or `frame`. Never use `Math.random()`, `Date.now()`, or `setInterval` in render code.
3. Verify code determinism before rendering: `python cutline.py clock-check <src_dir>`.
4. Master every raw render via `python pipelines/master_video.py raw.mp4 final.mp4 --gate`.
