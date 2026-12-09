#!/usr/bin/env python3
"""Offline tests for Milestone 4b & 5: hybrid wave dispatcher and graduated autonomy presets."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
DISPATCH = ROOT / "scripts" / "super-board-wave-dispatch.py"
SETUP = ROOT / "scripts" / "super-board-setup.py"


class WaveDispatchAndAutonomyTests(unittest.TestCase):
    def test_missing_verify_commands_halts_exit_9(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "cfg.json"
            cfg.write_text(json.dumps({"host": "hybrid", "verify_commands": []}))
            cards = json.dumps([{"number": 1, "status": "Ready", "title": "t"}])
            proc = subprocess.run(
                [sys.executable, str(DISPATCH), "--config", str(cfg), "--cards", cards],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 9)
            out = json.loads(proc.stdout)
            self.assertTrue(out["halted"])
            self.assertEqual(out["cards"][0]["finalStatus"], "halted")

    def test_dry_run_cross_provider_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "cfg.json"
            cfg.write_text(json.dumps({
                "host": "hybrid",
                "verify_commands": ["pytest"],
                "hybrid_routing": {
                    "default_host": "claude",
                    "fallback_host": "gemini",
                    "lanes": {
                        "build": {"host": "codex", "tier": "medium"},
                        "qa": {"host": "gemini", "tier": "medium"},
                        "review": {"host": "claude", "model": "opus"},
                    },
                },
            }))
            cards = json.dumps([
                {"number": 10, "status": "Ready", "title": "API", "labels": ["feature"]},
                {"number": 11, "status": "Ready", "title": "QA only", "labels": ["qa"]},
            ])
            proc = subprocess.run(
                [sys.executable, str(DISPATCH), "--config", str(cfg), "--cards", cards, "--dry-run"],
                capture_output=True,
                text=True,
                check=True,
            )
            out = json.loads(proc.stdout)
            self.assertFalse(out["halted"])
            c10, c11 = out["cards"]
            self.assertEqual([r["host"] for r in c10["routed"]], ["codex", "gemini", "claude"])
            self.assertEqual([r["lane"] for r in c11["routed"]], ["qa", "review"])

    def test_live_dispatch_with_fake_adapters_and_bounce_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            stub = p / "stub.py"
            stub.write_text(
                "import json, sys\n"
                "req = json.loads(sys.stdin.read())\n"
                "num = req['card']['number']\n"
                "lane = req['lane']\n"
                "if num == 2 and lane == 'qa':\n"
                "    print(json.dumps({'status':'bounced','column':'Ready','detail':'qa found bug'}))\n"
                "else:\n"
                "    col = {'build':'QA','qa':'Review','review':'Done'}[lane]\n"
                "    print(json.dumps({'status':'advanced','column':col,'detail':f\"{req['host']}:{lane}\",'prUrl':f'https://example/pr/{num}'}))\n"
            )
            cfg = p / "cfg.json"
            cfg.write_text(json.dumps({
                "host": "hybrid",
                "verify_commands": ["pytest"],
                "hybrid_routing": {
                    "default_host": "claude",
                    "lanes": {
                        "build": {"host": "codex"},
                        "qa": {"host": "gemini"},
                        "review": {"host": "claude", "model": "opus"},
                    },
                },
            }))
            cards = json.dumps([
                {"number": 1, "status": "Ready", "title": "Green", "labels": ["feature"]},
                {"number": 2, "status": "Ready", "title": "Bounced", "labels": ["bug"]},
            ])
            env = dict(os.environ)
            cmd = f"{sys.executable} {stub}"
            env["SB_LANE_CMD_CLAUDE"] = cmd
            env["SB_LANE_CMD_CODEX"] = cmd
            env["SB_LANE_CMD_GEMINI"] = cmd
            proc = subprocess.run(
                [sys.executable, str(DISPATCH), "--config", str(cfg), "--cards", cards],
                capture_output=True,
                text=True,
                env=env,
                check=True,
            )
            out = json.loads(proc.stdout)
            self.assertFalse(out["halted"])
            by_num = {c["number"]: c for c in out["cards"]}
            self.assertEqual(by_num[1]["finalStatus"], "advanced")
            self.assertEqual(by_num[1]["column"], "Done")
            self.assertEqual(by_num[1]["lanesRun"], "build:advanced → qa:advanced → review:advanced")
            self.assertEqual(by_num[2]["finalStatus"], "bounced")
            self.assertEqual(by_num[2]["column"], "Ready")
            self.assertEqual(by_num[2]["lanesRun"], "build:advanced → qa:bounced")

    def test_autonomy_preset_bootstrap_and_steady_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "cfg.json"
            cfg.write_text(json.dumps({"base_branch": "main", "merge_policy": {}}))

            p1 = subprocess.run(
                [sys.executable, str(SETUP), "autonomy-preset", str(cfg), "--mode", "bootstrap"],
                capture_output=True,
                text=True,
                check=True,
            )
            r1 = json.loads(p1.stdout)
            self.assertEqual(r1["merge_default"], "human")
            self.assertEqual(r1["mode"], "bootstrap")

            p2 = subprocess.run(
                [sys.executable, str(SETUP), "autonomy-preset", str(cfg), "--mode", "steady-state"],
                capture_output=True,
                text=True,
                check=True,
            )
            r2 = json.loads(p2.stdout)
            self.assertEqual(r2["merge_default"], "auto")
            self.assertEqual(r2["base_branch"], "staging")
            saved = json.loads(cfg.read_text())
            self.assertEqual(saved["autonomy_mode"], "steady-state")
            self.assertEqual(saved["merge_policy"]["auto_max_lines"], 400)


if __name__ == "__main__":
    unittest.main()
