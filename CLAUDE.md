# CLAUDE.md — Cutline Motion, Video & Audio Studio

Read [AGENTS.md](AGENTS.md) and [docs/TOOLS.md](docs/TOOLS.md) before starting any video, motion, or audio task.

- Use `python setup/install.py --check` to inspect available runtimes (`ffmpeg`, `ffprobe`, `node`, `python`, `yt-dlp`, `whisper-cli`, GPU).
- Always run `cutline.py` deterministic gates (`lint-storyboard`, `script-gate`, `clock-check`, `film-gate`, `subtitle-lint`) before marking a render complete.
- Keep all `.mp4`, `.wav`, and model weights inside `renders/` or `media/`.
