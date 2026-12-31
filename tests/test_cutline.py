import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CUTLINE = Path(__file__).resolve().parent.parent / "cutline.py"


def run_cutline(*args: str) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(CUTLINE), *args],
        capture_output=True,
        text=True,
    )
    return proc.returncode, json.loads(proc.stdout)


class TestCutline(unittest.TestCase):
    def test_lint_storyboard_clean_vs_sloppy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            clean_path = Path(td) / "clean.json"
            clean_path.write_text(json.dumps({
                "shots": [
                    {"duration_s": 2.5, "on_screen_text": "Cut the latency", "narration": "Most queues stall at peak load, but one lock-free ring fixes it.", "camera": "wide"},
                    {"duration_s": 4.0, "on_screen_text": "Ring buffer", "narration": "Instead of blocking writers, each slot advances atomically.", "camera": "ecu"},
                ]
            }), encoding="utf-8")
            rc, data = run_cutline("lint-storyboard", str(clean_path))
            self.assertEqual(rc, 0)
            self.assertTrue(data["ok"])

            sloppy_path = Path(td) / "sloppy.json"
            sloppy_path.write_text(json.dumps({
                "shots": [
                    {"duration_s": 9.0, "on_screen_text": "This is way too many words on screen at once", "narration": "Hey guys today I want to elevate your seamless workflow — unlock more."}
                ]
            }), encoding="utf-8")
            rc2, data2 = run_cutline("lint-storyboard", str(sloppy_path))
            self.assertEqual(rc2, 1)
            self.assertFalse(data2["ok"])
            self.assertGreaterEqual(len(data2["violations"]), 3)

    def test_beat_grid_and_drift(self) -> None:
        rc, data = run_cutline("beat-grid", "--bpm", "120", "--duration", "4.0", "--cues", "0.0,1.0,2.5")
        self.assertEqual(rc, 0)
        self.assertEqual(data["beat_s"], 0.5)
        self.assertEqual(data["bar_s"], 2.0)
        self.assertTrue(data["ok"])

        rc_bad, data_bad = run_cutline("beat-grid", "--bpm", "120", "--duration", "4.0", "--cues", "0.22")
        self.assertEqual(rc_bad, 1)
        self.assertFalse(data_bad["ok"])

    def test_clock_check_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_js = Path(td) / "bad.js"
            bad_js.write_text("function frame(t) { return Math.random() + Date.now(); }\n", encoding="utf-8")
            rc, data = run_cutline("clock-check", str(bad_js))
            self.assertEqual(rc, 1)
            self.assertEqual(len(data["violations"]), 2)

            good_js = Path(td) / "good.js"
            good_js.write_text("export function frame(t) { return Math.sin(t * 2.0); }\n", encoding="utf-8")
            rc2, data2 = run_cutline("clock-check", str(good_js))
            self.assertEqual(rc2, 0)
            self.assertTrue(data2["ok"])

    def test_film_gate_on_synthetic_mp4(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mp4 = Path(td) / "sample.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#184e3d:s=640x360:d=1.5",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=7", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(mp4),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            rc, data = run_cutline("film-gate", str(mp4), "--target-lufs", "-14.0")
            self.assertEqual(rc, 0, msg=f"film-gate failed: {data}")
            self.assertTrue(data["ok"])
            self.assertTrue(data["decode_ok"])
            self.assertIsNotNone(data["lufs"])

    def test_beat_sync_asymmetry_and_rehook_cadence(self) -> None:
        rc, data = run_cutline(
            "beat-sync",
            "--bpm", "120",
            "--duration", "48.0",
            "--cues", "0.0,2.0,22.0,44.0",
            "--entries", "0.9,1.1",
            "--exits", "0.4,0.45",
            "--rehooks", "22.0,44.0",
        )
        self.assertEqual(rc, 0, msg=f"beat-sync failed: {data}")
        self.assertTrue(data["ok"])

        rc_bad, data_bad = run_cutline(
            "beat-sync",
            "--bpm", "120",
            "--duration", "60.0",
            "--cues", "0.21",
            "--entries", "0.4",
            "--exits", "0.8",
            "--rehooks", "10.0",
        )
        self.assertEqual(rc_bad, 1)
        self.assertFalse(data_bad["ok"])
        self.assertGreaterEqual(len(data_bad["violations"]), 4)

    def test_script_gate_hook_continuity_and_text_budget(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            clean_path = Path(td) / "clean_script.json"
            clean_path.write_text(json.dumps({
                "beats": [
                    {
                        "duration_s": 3.0,
                        "visual": "Ledger page zooming into a single 400ms latency spike",
                        "on_screen_text": "Cut tail latency",
                        "narration": "A 400ms spike in Stripe checkout queues cost twelve percent of carts.",
                    },
                    {
                        "duration_s": 5.0,
                        "visual": "Ring buffer diagram advancing atomically",
                        "on_screen_text": "Lock free ring",
                        "narration": "Replacing the mutex with a ring buffer dropped that 400ms Stripe spike to 12ms.",
                    },
                ]
            }), encoding="utf-8")
            rc, data = run_cutline("script-gate", str(clean_path))
            self.assertEqual(rc, 0, msg=f"script-gate failed: {data}")
            self.assertTrue(data["ok"])
            self.assertEqual(data["text_dominant_pct"], 0.0)

            bad_path = Path(td) / "bad_script.json"
            bad_path.write_text(json.dumps({
                "beats": [
                    {
                        "duration_s": 4.0,
                        "visual": "",
                        "on_screen_text": "This hook has way too many words!",
                        "narration": "Hey guys today I want to talk about queues.",
                        "text_dominant": True,
                    },
                    {
                        "duration_s": 4.0,
                        "visual": "Generic office shot",
                        "on_screen_text": "Another slide",
                        "narration": "Everything works smoothly now.",
                    },
                ]
            }), encoding="utf-8")
            rc2, data2 = run_cutline("script-gate", str(bad_path))
            self.assertEqual(rc2, 1)
            self.assertFalse(data2["ok"])
            self.assertGreaterEqual(len(data2["violations"]), 4)

    def test_timeline_check_and_subtitle_lint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tl = Path(td) / "timeline.json"
            tl.write_text(json.dumps({
                "fps": "30",
                "tracks": {
                    "main": [
                        {"id": "c1", "start_s": 0.0, "end_s": 2.0},
                        {"id": "c2", "start_s": 2.5, "end_s": 4.0},
                    ],
                    "audio": [
                        {"id": "a1", "start_s": 0.0, "end_s": 2.0},
                        {"id": "a2", "start_s": 1.5, "end_s": 3.0},
                    ],
                },
            }), encoding="utf-8")
            rc_tl, data_tl = run_cutline("timeline-check", str(tl))
            self.assertEqual(rc_tl, 1)
            self.assertTrue(any("Main track unintended gap" in v for v in data_tl["violations"]))
            self.assertTrue(any("overlap" in v for v in data_tl["violations"]))

            srt = Path(td) / "subs.srt"
            srt.write_text(
                "1\n00:00:01,000 --> 00:00:03,000\nFirst line\n\n"
                "2\n00:00:02,500 --> 00:00:04,000\nOverlapping line\n",
                encoding="utf-8",
            )
            rc_sub, data_sub = run_cutline("subtitle-lint", str(srt))
            self.assertEqual(rc_sub, 1)
            self.assertTrue(any("Subtitle overlap" in v for v in data_sub["violations"]))

    def test_sfx_cue_rules_in_storyboard_and_script_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing_sfx = Path(td) / "missing_sfx.json"
            missing_sfx.write_text(json.dumps({
                "beats": [
                    {
                        "duration_s": 2.5,
                        "visual": "CRT monitor reveal of 400ms latency spike",
                        "on_screen_text": "Cut tail latency",
                        "narration": "A 400ms spike in Stripe queues cost twelve percent of carts.",
                        "transition": "crt_cut",
                        "emphasis": True,
                        "overlay": "pacman_sticker",
                    },
                    {
                        "duration_s": 4.0,
                        "visual": "Cutting mat diagram of ring buffer",
                        "on_screen_text": "Lock free ring",
                        "narration": "Replacing the mutex with a ring buffer dropped that 400ms Stripe spike to 12ms.",
                        "sfx": ["whoosh", "tick"],
                    },
                ]
            }), encoding="utf-8")

            rc_warn, data_warn = run_cutline("script-gate", str(missing_sfx))
            self.assertEqual(rc_warn, 0)
            self.assertEqual(data_warn["sfx_coverage"]["triggered_beats"], 2)
            self.assertEqual(data_warn["sfx_coverage"]["missing_beats"], 1)
            self.assertTrue(any("transition, emphasis, text_effect, overlay_pop" in w for w in data_warn["warnings"]))

            rc_strict, data_strict = run_cutline("script-gate", str(missing_sfx), "--require-sfx")
            self.assertEqual(rc_strict, 1)
            self.assertFalse(data_strict["ok"])
            self.assertTrue(any("missing SFX cue" in v for v in data_strict["violations"]))

            rc_sb, data_sb = run_cutline("lint-storyboard", str(missing_sfx), "--require-sfx")
            self.assertEqual(rc_sb, 1)
            self.assertEqual(data_sb["sfx_coverage"]["covered_beats"], 1)

    def test_safe_zone_valid_and_violations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good_layout.json"
            good.write_text(json.dumps({
                "eye_line_pct": 33.0,
                "overlays": [
                    {"id": "hook_card", "x_pct": 8, "y_pct": 14, "w_pct": 74, "h_pct": 12},
                    {"id": "caption", "x_pct": 8, "y_pct": 64, "w_pct": 74, "h_pct": 10},
                ],
            }), encoding="utf-8")
            rc_ok, data_ok = run_cutline("safe-zone", str(good))
            self.assertEqual(rc_ok, 0)
            self.assertTrue(data_ok["ok"])
            self.assertEqual(data_ok["checked_elements"], 2)

            bad = Path(tmp) / "bad_layout.json"
            bad.write_text(json.dumps({
                "eye_line_pct": 18.0,
                "overlays": [
                    {"id": "top_clash", "x_pct": 10, "y_pct": 5, "w_pct": 60, "h_pct": 10},
                    {"id": "bottom_clash", "x_pct": 10, "y_pct": 72, "w_pct": 70, "h_pct": 12},
                    {"id": "right_clash", "x_pct": 60, "y_pct": 50, "w_pct": 32, "h_pct": 15},
                ],
            }), encoding="utf-8")
            rc_bad, data_bad = run_cutline("safe-zone", str(bad))
            self.assertEqual(rc_bad, 1)
            self.assertFalse(data_bad["ok"])
            self.assertEqual(len(data_bad["violations"]), 4)

    def test_studio_installer_check_json(self) -> None:
        install_py = Path(__file__).resolve().parents[1] / "setup" / "install.py"
        proc = subprocess.run([sys.executable, str(install_py), "--check", "--json"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["studio"], "Cutline")
        self.assertIn("core", payload["profiles"])


if __name__ == "__main__":
    unittest.main()
