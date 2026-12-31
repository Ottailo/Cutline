#!/usr/bin/env python3
"""
Ottailo Cutline CLI — Executable Video, Motion & Audio Verification Gate.

Subcommands:
  lint-storyboard <file> [--script <txt>]   Check 0-3s hook, shot pacing (2-7s), text budget, buzzwords, causal pivots.
  film-gate <mp4> [--target-lufs -14.0]     Verify decode integrity, stream metadata, and EBU R128 LUFS/peak loudness.
  beat-grid --bpm <f> --duration <f>        Generate musical beat/bar grid and check cut timestamp drift.
  clock-check <path>                        Static determinism & single-clock gate (bans Math.random/Date.now/setInterval).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

BANNED_SLOP_WORDS = {
    "synergize", "spearhead", "cutting-edge", "elevate", "unleash",
    "revolutionary", "game-changer", "leverage", "delve", "tapestry",
    "seamless", "robust", "empower", "unlock",
}

THROAT_CLEAR_RE = re.compile(
    r"^\s*(?:hey\s+guys|hi\s+everyone|today\s+i\s+want\s+to|in\s+this\s+(?:video|post|reel)|welcome\s+back|let'?s\s+talk\s+about)\b",
    re.IGNORECASE,
)
CAUSAL_RE = re.compile(
    r"\b(?:but|yet|however|instead|therefore|because|until|except|turns\s+out|actually)\b",
    re.IGNORECASE,
)


def _load_storyboard(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        if isinstance(data, list):
            return {"shots": data}
        return data

    # Parse markdown storyboard: look for table rows or ## Shot / ## Beat headings
    shots: List[Dict[str, Any]] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and not stripped.startswith("|---") and not stripped.lower().startswith("| shot"):
            cols = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cols) >= 2:
                dur = None
                m = re.search(r"(\d+(?:\.\d+)?)\s*s", cols[1])
                if m:
                    dur = float(m.group(1))
                shots.append({
                    "id": cols[0],
                    "duration_s": dur if dur is not None else 4.0,
                    "on_screen_text": cols[2] if len(cols) > 2 else "",
                    "narration": cols[3] if len(cols) > 3 else "",
                    "camera": cols[4] if len(cols) > 4 else "",
                    "sfx": cols[5] if len(cols) > 5 else "",
                })
    return {"raw_text": raw, "shots": shots}


def _check_sfx_cues(beats: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Check the 4 audio-first SFX cue categories on each beat/shot:
    transition, emphasis, text_effect, overlay_pop.
    """
    missing: List[str] = []
    triggered_beats = 0
    covered_beats = 0
    for idx, beat in enumerate(beats):
        triggers: List[str] = []
        if beat.get("transition") or beat.get("transition_type"):
            triggers.append("transition")
        if beat.get("emphasis") or beat.get("important"):
            triggers.append("emphasis")
        if str(beat.get("on_screen_text") or beat.get("text") or beat.get("headline") or beat.get("text_effect") or "").strip():
            triggers.append("text_effect")
        if beat.get("overlay") or beat.get("overlays") or beat.get("sticker") or beat.get("popup"):
            triggers.append("overlay_pop")
        if not triggers:
            continue
        triggered_beats += 1
        sfx_val = beat.get("sfx") or beat.get("sfx_cues") or beat.get("sound_effect") or beat.get("sound_effects")
        has_sfx = bool(sfx_val) if not isinstance(sfx_val, str) else bool(sfx_val.strip())
        if has_sfx:
            covered_beats += 1
        else:
            missing.append(
                f"Shot/Beat {idx + 1}: missing SFX cue for {', '.join(triggers)} (audio-first rule)."
            )
    return {
        "triggered_beats": triggered_beats,
        "covered_beats": covered_beats,
        "missing_beats": triggered_beats - covered_beats,
        "messages": missing,
    }


def cmd_lint_storyboard(args: argparse.Namespace) -> int:
    sb_path = Path(args.input)
    if not sb_path.exists():
        print(json.dumps({"ok": False, "error": f"File not found: {sb_path}"}))
        return 1

    spec = _load_storyboard(sb_path)
    shots: List[Dict[str, Any]] = spec.get("beats") or spec.get("shots") or spec.get("scenes") or []
    extra_script = Path(args.script).read_text(encoding="utf-8") if args.script else ""

    violations: List[str] = []
    warnings: List[str] = []

    text_parts: List[str] = []
    if spec.get("voiceover") or spec.get("script"):
        text_parts.append(str(spec.get("voiceover") or spec.get("script")))
    if extra_script:
        text_parts.append(extra_script)

    total_duration = 0.0
    text_dominant_duration = 0.0
    consecutive_push_in = 0
    prev_camera = None

    for idx, shot in enumerate(shots):
        dur = float(shot.get("duration_s") or shot.get("duration") or 0.0)
        total_duration += dur
        if dur <= 0:
            violations.append(f"Shot {idx + 1}: missing or non-positive duration_s.")
        elif dur > 7.0:
            violations.append(f"Shot {idx + 1}: duration {dur}s exceeds 7.0s max without a state/camera beat.")
        elif dur < 1.5:
            warnings.append(f"Shot {idx + 1}: duration {dur}s is very short (<1.5s).")

        if idx == 0 and dur > 3.5:
            violations.append(f"Shot 1 (0-3s hook): duration {dur}s exceeds 3.5s hook window.")

        on_screen = str(shot.get("on_screen_text") or shot.get("text") or shot.get("headline") or "").strip()
        if on_screen:
            words = len(on_screen.split())
            if words > 8:
                violations.append(f"Shot {idx + 1}: on-screen text has {words} words (max 8).")
            if shot.get("text_dominant") or (words >= 4 and not shot.get("visual")):
                text_dominant_duration += dur

        narration = str(shot.get("narration") or "").strip()
        if narration:
            text_parts.append(narration)
        if on_screen:
            text_parts.append(on_screen)

        cam = str(shot.get("camera") or shot.get("shot_type") or "").strip().lower()
        if cam:
            if prev_camera and cam == prev_camera:
                warnings.append(f"Shot {idx + 1}: repeats adjacent camera/shot_type '{cam}'.")
            if "push" in cam:
                consecutive_push_in += 1
                if consecutive_push_in > 3:
                    violations.append(f"Shot {idx + 1}: >3 consecutive push-in shots.")
            else:
                consecutive_push_in = 0
            prev_camera = cam

    if total_duration > 0 and (text_dominant_duration / total_duration) > 0.30:
        pct = round((text_dominant_duration / total_duration) * 100, 1)
        violations.append(f"Text-dominant shots are {pct}% of runtime (max 30%).")

    full_text = "\n".join(text_parts).strip() or str(spec.get("raw_text") or "")
    if full_text:
        first_line = full_text.splitlines()[0].strip()
        if THROAT_CLEAR_RE.search(first_line):
            violations.append("Opening hook uses throat-clearing filler; lead with Subject + Stakes.")
        if len(first_line.split()) > 18:
            violations.append(f"Opening line has {len(first_line.split())} words (max 18 for 0-3s hook).")

        lower = full_text.lower()
        slop_hits = sorted(w for w in BANNED_SLOP_WORDS if re.search(rf"\b{re.escape(w)}\b", lower))
        if slop_hits:
            violations.append(f"Banned slop/buzzwords found: {slop_hits}")
        if "—" in full_text:
            violations.append("Em-dash (—) found in copy; replace with period or colon.")
        if len(full_text.split()) > 30 and not CAUSAL_RE.search(full_text):
            warnings.append("No causal pivot ('but', 'instead', 'therefore', 'turns out') detected.")

    if not shots and not full_text:
        violations.append("Storyboard contains no shots/beats and no script text.")

    sfx_report = _check_sfx_cues(shots)
    if getattr(args, "require_sfx", False):
        violations.extend(sfx_report["messages"])
    else:
        warnings.extend(sfx_report["messages"])

    score = max(0, 100 - len(violations) * 18 - len(warnings) * 5)
    result = {
        "ok": len(violations) == 0,
        "score": score,
        "shot_count": len(shots),
        "total_duration_s": round(total_duration, 3),
        "sfx_coverage": {
            "triggered_beats": sfx_report["triggered_beats"],
            "covered_beats": sfx_report["covered_beats"],
            "missing_beats": sfx_report["missing_beats"],
        },
        "violations": violations,
        "warnings": warnings,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def _parse_fps(rate_str: str) -> float:
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        d = float(den)
        return round(float(num) / d, 3) if d else 0.0
    return round(float(rate_str), 3) if rate_str else 0.0


def cmd_film_gate(args: argparse.Namespace) -> int:
    mp4_path = Path(args.video)
    if not mp4_path.exists():
        print(json.dumps({"ok": False, "error": f"Video not found: {mp4_path}"}))
        return 2

    # 1. Stream probe
    probe_proc = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
            "-of", "json", str(mp4_path),
        ],
        capture_output=True, text=True,
    )
    if probe_proc.returncode != 0:
        print(json.dumps({"ok": False, "error": "ffprobe failed", "stderr": probe_proc.stderr.strip()}))
        return 2

    probe = json.loads(probe_proc.stdout)
    streams = probe.get("streams", [])
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration_s = round(float(probe.get("format", {}).get("duration", 0.0)), 3)

    # 2. Decode integrity
    decode_proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(mp4_path), "-f", "null", "-"],
        capture_output=True, text=True,
    )
    decode_ok = decode_proc.returncode == 0

    violations: List[str] = []
    warnings: List[str] = []
    if not vstream:
        violations.append("Missing video stream.")
    if not decode_ok:
        violations.append(f"Decode integrity failed: {decode_proc.stderr.strip()}")
    if duration_s <= 0:
        violations.append("Video duration is <= 0s.")

    lufs: Optional[float] = None
    true_peak: Optional[float] = None

    if astream:
        ebur = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4_path), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True,
        )
        lufs_m = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", ebur.stderr)
        peak_m = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", ebur.stderr)
        lra_m = re.findall(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", ebur.stderr)
        if lufs_m:
            lufs = float(lufs_m[-1])
            target = float(args.target_lufs)
            if abs(lufs - target) > 3.5:
                violations.append(f"Integrated loudness {lufs} LUFS deviates >3.5 LU from target {target} LUFS.")
            elif abs(lufs - target) > 2.0:
                warnings.append(f"Integrated loudness {lufs} LUFS is slightly off target {target} LUFS.")
        if peak_m:
            true_peak = float(peak_m[-1])
            if true_peak > float(args.max_dbtp):
                violations.append(f"True peak {true_peak} dBFS exceeds ceiling {args.max_dbtp} dBFS.")
    elif not args.allow_no_audio:
        warnings.append("No audio stream present (use --allow-no-audio for silent plates).")

    black_intervals: List[Dict[str, float]] = []
    silence_intervals: List[Dict[str, float]] = []
    if getattr(args, "qc", False) and decode_ok:
        bd = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4_path), "-vf", "blackdetect=d=0.5:pix_th=0.10", "-f", "null", "-"],
            capture_output=True, text=True,
        )
        for m in re.finditer(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", bd.stderr):
            black_intervals.append({"start": float(m.group(1)), "end": float(m.group(2)), "duration": float(m.group(3))})
        if black_intervals:
            warnings.append(f"Detected {len(black_intervals)} black-frame interval(s) >= 0.5s.")
        if astream:
            sd = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4_path), "-af", "silencedetect=n=-50dB:d=1.0", "-f", "null", "-"],
                capture_output=True, text=True,
            )
            starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", sd.stderr)]
            ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", sd.stderr)]
            for s, e in zip(starts, ends):
                silence_intervals.append({"start": s, "end": e, "duration": round(e - s, 3)})
            if silence_intervals:
                warnings.append(f"Detected {len(silence_intervals)} audio silence dropout(s) >= 1.0s.")

    result = {
        "ok": len(violations) == 0,
        "video": str(mp4_path),
        "duration_s": duration_s,
        "width": vstream.get("width") if vstream else None,
        "height": vstream.get("height") if vstream else None,
        "fps": _parse_fps(vstream.get("r_frame_rate", "0")) if vstream else 0.0,
        "decode_ok": decode_ok,
        "has_audio": astream is not None,
        "lufs": lufs,
        "true_peak_dbfs": true_peak,
        "lra_lu": float(lra_m[-1]) if (astream and lra_m) else None,
        "black_intervals": black_intervals,
        "silence_intervals": silence_intervals,
        "violations": violations,
        "warnings": warnings,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 2


def cmd_beat_grid(args: argparse.Namespace) -> int:
    bpm = float(args.bpm)
    duration = float(args.duration)
    bpb = int(args.beats_per_bar)
    if bpm <= 0 or duration <= 0 or bpb <= 0:
        print(json.dumps({"ok": False, "error": "bpm, duration, and beats_per_bar must be > 0"}))
        return 1

    beat_s = 60.0 / bpm
    bar_s = beat_s * bpb
    beats: List[float] = []
    t = 0.0
    while t <= duration + 1e-9:
        beats.append(round(t, 4))
        t += beat_s
    bars = [beats[i] for i in range(0, len(beats), bpb)]

    alignment: List[Dict[str, Any]] = []
    violations: List[str] = []
    if args.cues:
        cues = [float(x.strip()) for x in args.cues.split(",") if x.strip()]
        for cue in cues:
            nearest = min(beats, key=lambda b: abs(b - cue))
            drift_ms = round((cue - nearest) * 1000.0, 2)
            on_beat = abs(drift_ms) <= float(args.tolerance_ms)
            if not on_beat:
                violations.append(f"Cue {cue}s drifts {drift_ms}ms from nearest beat {nearest}s (tolerance ±{args.tolerance_ms}ms).")
            alignment.append({"cue_s": cue, "nearest_beat_s": nearest, "drift_ms": drift_ms, "on_beat": on_beat})

    result = {
        "ok": len(violations) == 0,
        "bpm": bpm,
        "beats_per_bar": bpb,
        "beat_s": round(beat_s, 4),
        "bar_s": round(bar_s, 4),
        "total_beats": len(beats),
        "beats": beats,
        "bars": bars,
        "alignment": alignment,
        "violations": violations,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


DETERMINISM_PATTERNS = [
    ("Math.random()", re.compile(r"\bMath\.random\s*\(")),
    ("Date.now()", re.compile(r"\bDate\.now\s*\(")),
    ("new Date()", re.compile(r"\bnew\s+Date\s*\(")),
    ("performance.now()", re.compile(r"\bperformance\.now\s*\(")),
    ("setInterval()", re.compile(r"\bsetInterval\s*\(")),
    ("random.random()", re.compile(r"\brandom\.(?:random|randint|uniform|choice)\s*\(")),
    ("time.time()", re.compile(r"\btime\.(?:time|monotonic|perf_counter)\s*\(")),
]


def _check_file_clock(file_path: Path) -> Dict[str, Any]:
    text = file_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    violations: List[str] = []
    warnings: List[str] = []

    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("//") or stripped.startswith("#"):
            continue
        for label, pat in DETERMINISM_PATTERNS:
            if pat.search(line):
                violations.append(f"{file_path.name}:{lineno}: non-deterministic call {label}")

    if file_path.suffix.lower() in (".html", ".htm"):
        scenes = re.findall(r'<section[^>]*class="[^"]*\bscene\b[^"]*"[^>]*>(.*?)</section>', text, re.DOTALL)
        for i, scene in enumerate(scenes, 1):
            line_count = len(re.findall(r'class="[^"]*\bline\b[^"]*"', scene))
            if line_count >= 3:
                violations.append(f"{file_path.name}: scene {i} has {line_count} .line elements (Anti-PPT max 2).")
        if "transition: all" in text or "transition:all" in text:
            violations.append(f"{file_path.name}: uses banned 'transition: all'.")
        if "animate-pulse" in text:
            violations.append(f"{file_path.name}: uses banned 'animate-pulse'.")
        if scenes and "OPENER" not in text and "tl.time" not in text:
            warnings.append(f"{file_path.name}: scene markup found without window.OPENER or tl.time() master clock.")

    if "remotion" in text and file_path.suffix.lower() in (".ts", ".tsx", ".js", ".jsx"):
        if "useCurrentFrame" not in text:
            warnings.append(f"{file_path.name}: imports remotion without useCurrentFrame() clock.")

    return {"violations": violations, "warnings": warnings}


def cmd_clock_check(args: argparse.Namespace) -> int:
    target = Path(args.target)
    if not target.exists():
        print(json.dumps({"ok": False, "error": f"Target not found: {target}"}))
        return 1

    exts = {".js", ".mjs", ".ts", ".tsx", ".jsx", ".html", ".htm", ".py"}
    files = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in exts)

    all_violations: List[str] = []
    all_warnings: List[str] = []
    for f in files:
        res = _check_file_clock(f)
        all_violations.extend(res["violations"])
        all_warnings.extend(res["warnings"])

    result = {
        "ok": len(all_violations) == 0,
        "files_checked": len(files),
        "violations": all_violations,
        "warnings": all_warnings,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


PUNCTUATION_RE = re.compile(r"[.,!?;:\u2014\-]")


def _parse_float_csv(raw: Optional[str]) -> List[float]:
    if not raw:
        return []
    return [float(x.strip()) for x in raw.split(",") if x.strip()]


def cmd_beat_sync(args: argparse.Namespace) -> int:
    spec: Dict[str, Any] = {}
    if args.timeline:
        tl_path = Path(args.timeline)
        if not tl_path.exists():
            print(json.dumps({"ok": False, "error": f"Timeline not found: {tl_path}"}))
            return 1
        spec = json.loads(tl_path.read_text(encoding="utf-8"))

    bpm = float(args.bpm if args.bpm is not None else spec.get("bpm", 0))
    duration = float(args.duration if args.duration is not None else (spec.get("duration_s") or spec.get("duration") or 0))
    bpb = int(spec.get("beats_per_bar", args.beats_per_bar))
    if bpm <= 0 or duration <= 0 or bpb <= 0:
        print(json.dumps({"ok": False, "error": "bpm, duration, and beats_per_bar must be > 0"}))
        return 1

    beat_s = 60.0 / bpm
    bar_s = beat_s * bpb
    beats: List[float] = []
    t = 0.0
    while t <= duration + 1e-9:
        beats.append(round(t, 4))
        t += beat_s
    bars = [beats[i] for i in range(0, len(beats), bpb)]

    violations: List[str] = []
    warnings: List[str] = []

    # 1. BPM / bar-grid cue alignment
    cues = _parse_float_csv(args.cues) or [float(x) for x in (spec.get("cues") or spec.get("cuts") or [])]
    alignment: List[Dict[str, Any]] = []
    for cue in cues:
        nearest = min(beats, key=lambda b: abs(b - cue))
        drift_ms = round((cue - nearest) * 1000.0, 2)
        on_beat = abs(drift_ms) <= float(args.tolerance_ms)
        if not on_beat:
            violations.append(f"Cue {cue}s drifts {drift_ms}ms from nearest beat {nearest}s (tolerance ±{args.tolerance_ms}ms).")
        alignment.append({"cue_s": cue, "nearest_beat_s": nearest, "drift_ms": drift_ms, "on_beat": on_beat})

    # 2. Entry/exit asymmetry check (slow in 0.7-1.3s, fast out 0.35-0.55s)
    entries = _parse_float_csv(args.entries)
    exits = _parse_float_csv(args.exits)
    shots = spec.get("shots") or spec.get("beats") or []
    for idx, shot in enumerate(shots):
        if "enter_s" in shot or "in_s" in shot:
            entries.append(float(shot.get("enter_s") if "enter_s" in shot else shot["in_s"]))
        if "exit_s" in shot or "out_s" in shot:
            exits.append(float(shot.get("exit_s") if "exit_s" in shot else shot["out_s"]))

    asymmetry_checks: List[Dict[str, Any]] = []
    for i, enter_s in enumerate(entries):
        if not (0.7 <= enter_s <= 1.3):
            violations.append(f"Entry {i + 1} duration {enter_s}s outside slow-in range [0.7s, 1.3s].")
    for i, exit_s in enumerate(exits):
        if not (0.35 <= exit_s <= 0.55):
            violations.append(f"Exit {i + 1} duration {exit_s}s outside fast-out range [0.35s, 0.55s].")
    for i in range(min(len(entries), len(exits))):
        e_in, e_out = entries[i], exits[i]
        is_asym = e_in > e_out
        if not is_asym:
            violations.append(f"Transition {i + 1}: enter {e_in}s <= exit {e_out}s; motion must be asymmetric (slow in, fast out).")
        asymmetry_checks.append({"index": i + 1, "enter_s": e_in, "exit_s": e_out, "asymmetric": is_asym})

    # 3. 20-25s re-hook cadence validator
    rehooks = _parse_float_csv(args.rehooks) or [float(x) for x in (spec.get("rehooks") or spec.get("rehook_s") or [])]
    if not rehooks and shots:
        cursor = 0.0
        for shot in shots:
            dur = float(shot.get("duration_s") or shot.get("duration") or 0.0)
            if shot.get("is_rehook") or shot.get("role") == "rehook" or shot.get("beat_type") == "rehook":
                rehooks.append(round(cursor, 3))
            cursor += dur
    rehooks = sorted(set(r for r in rehooks if 0.0 < r < duration))

    rehook_gaps: List[float] = []
    if duration > 25.0:
        markers = [0.0, *rehooks, duration]
        for a, b in zip(markers, markers[1:]):
            gap = round(b - a, 3)
            rehook_gaps.append(gap)
            if gap > 25.0:
                violations.append(f"Re-hook gap {a}s -> {b}s is {gap}s (exceeds 25.0s max cadence).")
            elif b < duration and gap < 15.0:
                warnings.append(f"Re-hook gap {a}s -> {b}s is {gap}s (tighter than 20-25s cadence).")

    result = {
        "ok": len(violations) == 0,
        "bpm": bpm,
        "beats_per_bar": bpb,
        "beat_s": round(beat_s, 4),
        "bar_s": round(bar_s, 4),
        "duration_s": duration,
        "bars": bars,
        "alignment": alignment,
        "asymmetry": asymmetry_checks,
        "rehooks_s": rehooks,
        "rehook_gaps_s": rehook_gaps,
        "violations": violations,
        "warnings": warnings,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def _extract_concrete_tokens(text: str) -> set[str]:
    numbers = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", text))
    # Proper nouns / named entities (non-sentence-initial or multi-char capitalized words)
    words = re.findall(r"\b[A-Z][a-zA-Z0-9_-]{2,}\b", text)
    stop = {"The", "This", "That", "When", "Where", "Most", "Every", "Instead", "Because", "However"}
    entities = {w.lower() for w in words if w not in stop}
    return numbers | entities


def cmd_script_gate(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    if not in_path.exists():
        print(json.dumps({"ok": False, "error": f"File not found: {in_path}"}))
        return 1

    spec = _load_storyboard(in_path)
    beats: List[Dict[str, Any]] = spec.get("beats") or spec.get("shots") or spec.get("scenes") or []
    violations: List[str] = []
    warnings: List[str] = []

    if not beats:
        print(json.dumps({"ok": False, "error": "Script contains no beats/shots.", "violations": ["No beats/shots found."]}))
        return 1

    # 1. 3-part hook alignment (visual / text <=5 words zero punctuation / spoken)
    hook = spec.get("hook") if isinstance(spec.get("hook"), dict) else {}
    first = beats[0]
    hook_visual = str(hook.get("visual") or first.get("visual") or "").strip()
    hook_text = str(hook.get("text") or first.get("on_screen_text") or first.get("text") or first.get("headline") or "").strip()
    hook_spoken = str(hook.get("spoken") or first.get("narration") or first.get("spoken") or "").strip()

    if not hook_visual:
        violations.append("3-part hook missing 'visual' description.")
    if not hook_text:
        violations.append("3-part hook missing on-screen 'text'.")
    else:
        word_count = len(hook_text.split())
        if word_count > 5:
            violations.append(f"Hook on-screen text has {word_count} words (max 5).")
        if PUNCTUATION_RE.search(hook_text):
            violations.append(f"Hook on-screen text '{hook_text}' contains punctuation (must be zero punctuation).")
    if not hook_spoken:
        violations.append("3-part hook missing 'spoken' narration line.")
    elif THROAT_CLEAR_RE.search(hook_spoken):
        violations.append("Hook spoken line uses throat-clearing filler; lead with Subject + Stakes.")

    # 2. Concrete-example continuity check
    explicit_example = str(spec.get("concrete_example") or first.get("concrete_example") or "").strip().lower()
    opening_corpus = " ".join([hook_visual, hook_text, hook_spoken, str(beats[1].get("narration", "")) if len(beats) > 1 else ""])
    opening_tokens = _extract_concrete_tokens(opening_corpus)
    if explicit_example:
        opening_tokens.add(explicit_example)

    later_beats = beats[1:] if len(beats) > 2 else []
    if len(beats) < 2:
        violations.append("Concrete-example continuity requires >= 2 beats.")
    else:
        later_corpus = " ".join(
            f"{b.get('visual', '')} {b.get('on_screen_text', '')} {b.get('narration', '')} {b.get('spoken', '')} {b.get('concrete_example', '')}"
            for b in beats[1:]
        ).lower()
        # Check last beat or later beats for continuity of concrete tokens or explicit callback
        has_callback_flag = any(bool(b.get("continuity_ref") or b.get("callback")) for b in beats[1:])
        matched_tokens = sorted(tok for tok in opening_tokens if tok in later_corpus)
        if not matched_tokens and not has_callback_flag:
            violations.append("No concrete-example continuity detected between opening hook and subsequent beats.")

    # 3. <=30% text-dominant runtime check
    total_duration = 0.0
    text_dominant_duration = 0.0
    for b in beats:
        dur = float(b.get("duration_s") or b.get("duration") or 0.0)
        total_duration += dur
        has_text = bool(str(b.get("on_screen_text") or b.get("text") or b.get("headline") or "").strip())
        has_visual = bool(str(b.get("visual") or b.get("b_roll") or b.get("action") or "").strip())
        if b.get("text_dominant") or (has_text and not has_visual):
            text_dominant_duration += dur

    text_pct = round((text_dominant_duration / total_duration) * 100.0, 2) if total_duration > 0 else 0.0
    if text_pct > float(args.max_text_pct):
        violations.append(f"Text-dominant runtime is {text_pct}% (max {args.max_text_pct}%).")

    sfx_report = _check_sfx_cues(beats)
    if getattr(args, "require_sfx", False):
        violations.extend(sfx_report["messages"])
    else:
        warnings.extend(sfx_report["messages"])

    result = {
        "ok": len(violations) == 0,
        "beat_count": len(beats),
        "total_duration_s": round(total_duration, 3),
        "text_dominant_pct": text_pct,
        "sfx_coverage": {
            "triggered_beats": sfx_report["triggered_beats"],
            "covered_beats": sfx_report["covered_beats"],
            "missing_beats": sfx_report["missing_beats"],
        },
        "hook": {
            "has_visual": bool(hook_visual),
            "text_words": len(hook_text.split()) if hook_text else 0,
            "zero_punctuation": bool(hook_text) and not bool(PUNCTUATION_RE.search(hook_text)),
            "has_spoken": bool(hook_spoken),
        },
        "violations": violations,
        "warnings": warnings,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


_TICKS_PER_SECOND = 120_000
_TICKS_PER_FRAME = {
    "23.976": 5005,
    "24": 5000,
    "25": 4800,
    "29.97": 4004,
    "30": 4000,
    "60": 2000,
}


def cmd_timeline_check(args: argparse.Namespace) -> int:
    """Validate multi-track timeline intervals using 120,000 ticks/sec integer MediaTime (OpenCut pattern)."""
    in_path = Path(args.input)
    if not in_path.exists():
        print(json.dumps({"ok": False, "error": f"File not found: {in_path}"}))
        return 1
    data = json.loads(in_path.read_text(encoding="utf-8"))
    fps_key = str(data.get("fps") or args.fps or "30")
    tpf = _TICKS_PER_FRAME.get(fps_key, round(_TICKS_PER_SECOND / float(fps_key)))
    tracks = data.get("tracks") or {}
    violations: List[str] = []
    warnings: List[str] = []

    for track_name, clips in tracks.items():
        if not isinstance(clips, list):
            continue
        parsed: List[tuple[int, int, str]] = []
        for idx, clip in enumerate(clips):
            cid = str(clip.get("id") or f"{track_name}[{idx}]")
            s_ticks = round(float(clip.get("start_s", 0.0)) * _TICKS_PER_SECOND)
            e_ticks = round(float(clip.get("end_s", 0.0)) * _TICKS_PER_SECOND)
            if e_ticks <= s_ticks:
                violations.append(f"Track '{track_name}' clip '{cid}' has non-positive duration ({s_ticks}..{e_ticks} ticks).")
            if s_ticks % tpf != 0 or e_ticks % tpf != 0:
                warnings.append(f"Track '{track_name}' clip '{cid}' is not aligned to {fps_key}fps frame grid ({tpf} ticks/frame).")
            parsed.append((s_ticks, e_ticks, cid))
        parsed.sort(key=lambda x: x[0])
        for (s1, e1, id1), (s2, e2, id2) in zip(parsed, parsed[1:]):
            if s2 < e1:
                violations.append(f"Track '{track_name}' overlap between '{id1}' and '{id2}' ({e1 - s2} ticks).")
            elif track_name == "main" and s2 > e1:
                violations.append(f"Main track unintended gap between '{id1}' and '{id2}' ({s2 - e1} ticks).")

    res = {"ok": len(violations) == 0, "fps": fps_key, "ticks_per_frame": tpf, "violations": violations, "warnings": warnings}
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


def _parse_srt_ts(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return 0.0


def cmd_subtitle_lint(args: argparse.Namespace) -> int:
    """Lint .srt/.vtt subtitles for overlapping cues, inverted timestamps, empty text, and line length."""
    in_path = Path(args.input)
    if not in_path.exists():
        print(json.dumps({"ok": False, "error": f"File not found: {in_path}"}))
        return 1
    raw = in_path.read_text(encoding="utf-8", errors="replace").strip()
    blocks = re.split(r"\r?\n\r?\n+", raw)
    cues: List[tuple[float, float, int]] = []
    violations: List[str] = []
    warnings: List[str] = []
    ts_re = re.compile(r"(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})")

    for b_idx, block in enumerate(blocks, 1):
        lines = [l.rstrip() for l in block.splitlines() if l.strip()]
        if not lines or lines[0].upper().startswith("WEBVTT"):
            continue
        ts_idx = next((i for i, l in enumerate(lines) if ts_re.search(l)), -1)
        if ts_idx < 0:
            continue
        m = ts_re.search(lines[ts_idx])
        start_s, end_s = _parse_srt_ts(m.group(1)), _parse_srt_ts(m.group(2))
        text_lines = lines[ts_idx + 1:]
        if end_s <= start_s:
            violations.append(f"Cue #{b_idx}: end {end_s}s <= start {start_s}s.")
        if not text_lines:
            violations.append(f"Cue #{b_idx}: empty subtitle text.")
        for tl in text_lines:
            if len(tl) > int(args.max_chars):
                warnings.append(f"Cue #{b_idx}: line length {len(tl)} > {args.max_chars} chars.")
        cues.append((start_s, end_s, b_idx))

    for (s1, e1, id1), (s2, e2, id2) in zip(cues, cues[1:]):
        if s2 < e1:
            violations.append(f"Subtitle overlap: cue #{id1} (ends {e1}s) overlaps cue #{id2} (starts {s2}s).")

    res = {"ok": len(violations) == 0, "cue_count": len(cues), "violations": violations, "warnings": warnings}
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


def _to_pct(val: Any, total: float) -> Optional[float]:
    if val is None:
        return None
    try:
        return (float(val) / total) * 100.0
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def cmd_safe_zone(args: argparse.Namespace) -> int:
    """Validate 9:16 Reel/Shorts overlay bounding boxes & eye-line against IG UI safe zones."""
    path = Path(args.input)
    if not path.exists():
        print(json.dumps({"ok": False, "error": f"File not found: {path}"}))
        return 1
    data = json.loads(path.read_text(encoding="utf-8"))
    width = float(data.get("width") or args.width)
    height = float(data.get("height") or args.height)

    elements = data.get("overlays") or data.get("elements") or data.get("beats") or data.get("shots") or []
    violations: List[str] = []
    warnings: List[str] = []
    checked = 0

    eye_line = data.get("eye_line_pct")
    if eye_line is not None:
        try:
            el = float(eye_line)
            if el < 25.0 or el > 42.0:
                violations.append(f"eye_line_pct={el:.1f}% outside upper-third target [25.0%, 42.0%].")
        except (TypeError, ValueError):
            violations.append(f"Invalid eye_line_pct: {eye_line!r}")

    for idx, item in enumerate(elements, start=1):
        if not isinstance(item, dict):
            continue
        x_pct = item.get("x_pct") if item.get("x_pct") is not None else _to_pct(item.get("x"), width)
        y_pct = item.get("y_pct") if item.get("y_pct") is not None else _to_pct(item.get("y"), height)
        w_pct = item.get("w_pct") if item.get("w_pct") is not None else _to_pct(item.get("w"), width)
        h_pct = item.get("h_pct") if item.get("h_pct") is not None else _to_pct(item.get("h"), height)
        if y_pct is None and h_pct is None and x_pct is None and w_pct is None:
            continue
        checked += 1
        label = item.get("id") or item.get("name") or f"Element #{idx}"
        x0 = float(x_pct or 0.0)
        y0 = float(y_pct or 0.0)
        x1 = x0 + float(w_pct or 0.0)
        y1 = y0 + float(h_pct or 0.0)

        if y0 < 12.0:
            violations.append(f"{label}: top y={y0:.1f}% intrudes into top 12% status/header zone.")
        if y1 > 78.0:
            violations.append(f"{label}: bottom y={y1:.1f}% intrudes into bottom 22% caption/CTA zone.")
        if x1 > 86.0 and y1 > 45.0:
            violations.append(f"{label}: right x={x1:.1f}% (y={y1:.1f}%) intrudes into right 14% IG button column.")

    if checked == 0 and eye_line is None:
        warnings.append("No positioned overlays (x_pct/y_pct or x/y) or eye_line_pct found to check.")

    res = {"ok": len(violations) == 0, "checked_elements": checked, "violations": violations, "warnings": warnings}
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cutline", description="Ottailo Cutline Video/Motion Verification Gate")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sb = sub.add_parser("lint-storyboard", help="Lint storyboard JSON or Markdown for hook, pacing, and slop")
    p_sb.add_argument("input", help="Path to storyboard .json or .md")
    p_sb.add_argument("--script", help="Optional companion script .txt")
    p_sb.add_argument("--require-sfx", action="store_true", help="Fail if transition, emphasis, text_effect, or overlay beats lack SFX cues")
    p_sb.set_defaults(func=cmd_lint_storyboard)

    p_fg = sub.add_parser("film-gate", help="Verify MP4 decode integrity, streams, and EBU R128 LUFS")
    p_fg.add_argument("video", help="Path to .mp4 video")
    p_fg.add_argument("--target-lufs", type=float, default=-14.0)
    p_fg.add_argument("--max-dbtp", type=float, default=-1.0)
    p_fg.add_argument("--allow-no-audio", action="store_true")
    p_fg.add_argument("--qc", action="store_true", help="Also run ffmpeg blackdetect and silencedetect")
    p_fg.set_defaults(func=cmd_film_gate)

    p_bg = sub.add_parser("beat-grid", help="Compute BPM beat/bar grid and check cut alignment")
    p_bg.add_argument("--bpm", type=float, required=True)
    p_bg.add_argument("--duration", type=float, required=True)
    p_bg.add_argument("--beats-per-bar", type=int, default=4)
    p_bg.add_argument("--cues", help="Comma-separated cut timestamps in seconds")
    p_bg.add_argument("--tolerance-ms", type=float, default=60.0)
    p_bg.set_defaults(func=cmd_beat_grid)

    p_cc = sub.add_parser("clock-check", help="Check JS/TS/HTML/Python files for determinism & single-clock")
    p_cc.add_argument("target", help="File or directory to check")
    p_cc.set_defaults(func=cmd_clock_check)

    p_bs = sub.add_parser("beat-sync", help="Validate BPM/bar-grid alignment, entry/exit asymmetry, and 20-25s re-hook cadence")
    p_bs.add_argument("--bpm", type=float, help="Tempo in BPM")
    p_bs.add_argument("--duration", type=float, help="Total duration in seconds")
    p_bs.add_argument("--beats-per-bar", type=int, default=4)
    p_bs.add_argument("--cues", help="Comma-separated cut timestamps in seconds")
    p_bs.add_argument("--entries", help="Comma-separated entry durations in seconds (target 0.7-1.3s)")
    p_bs.add_argument("--exits", help="Comma-separated exit durations in seconds (target 0.35-0.55s)")
    p_bs.add_argument("--rehooks", help="Comma-separated re-hook timestamps in seconds (target 20-25s cadence)")
    p_bs.add_argument("--timeline", help="Optional timeline JSON file")
    p_bs.add_argument("--tolerance-ms", type=float, default=60.0)
    p_bs.set_defaults(func=cmd_beat_sync)

    p_sg = sub.add_parser("script-gate", help="Validate 3-part hook alignment, concrete-example continuity, and <=30%% text-dominant runtime")
    p_sg.add_argument("input", help="Path to script/storyboard .json")
    p_sg.add_argument("--max-text-pct", type=float, default=30.0)
    p_sg.add_argument("--require-sfx", action="store_true", help="Fail if transition, emphasis, text_effect, or overlay beats lack SFX cues")
    p_sg.set_defaults(func=cmd_script_gate)

    p_tl = sub.add_parser("timeline-check", help="Validate multi-track timeline JSON for overlaps, main-track gaps, and frame-grid ticks")
    p_tl.add_argument("input", help="Path to timeline .json")
    p_tl.add_argument("--fps", default="30")
    p_tl.set_defaults(func=cmd_timeline_check)

    p_sub = sub.add_parser("subtitle-lint", help="Lint .srt/.vtt subtitles for overlaps, inverted times, and line length")
    p_sub.add_argument("input", help="Path to .srt or .vtt file")
    p_sub.add_argument("--max-chars", type=int, default=42)
    p_sub.set_defaults(func=cmd_subtitle_lint)

    p_sz = sub.add_parser("safe-zone", help="Validate 9:16 Reel overlay bounding boxes & eye-line against IG UI safe zones")
    p_sz.add_argument("input", help="Path to layout/storyboard .json")
    p_sz.add_argument("--width", type=float, default=1080.0)
    p_sz.add_argument("--height", type=float, default=1920.0)
    p_sz.set_defaults(func=cmd_safe_zone)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
