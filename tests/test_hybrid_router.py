#!/usr/bin/env python3
"""Offline tests for Milestone 4: hybrid multi-host lane routing & quota fallback."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
ROUTER = ROOT / "scripts" / "super-board-hybrid-router.py"


def run_router(cfg: dict, *extra: str) -> tuple[int, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        cpath = Path(tmp) / "cfg.json"
        cpath.write_text(json.dumps(cfg), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROUTER), "--config", str(cpath), *extra],
            capture_output=True,
            text=True,
        )
        return proc.returncode, json.loads(proc.stdout)


class HybridRouterTests(unittest.TestCase):
    def test_cross_provider_lane_routing(self) -> None:
        cfg = {
            "host": "hybrid",
            "hybrid_routing": {
                "default_host": "claude",
                "fallback_host": "gemini",
                "lanes": {
                    "preflight": {"host": "claude", "model": "haiku"},
                    "build": {"host": "codex", "tier": "medium"},
                    "qa": {"host": "gemini", "tier": "medium"},
                    "review": {"host": "claude", "model": "opus"},
                },
            },
        }
        rc, build = run_router(cfg, "--lane", "build", "--complexity", "high")
        self.assertEqual(rc, 0)
        self.assertEqual(build["host"], "codex")
        self.assertEqual(build["model"], "gpt-6-astra")

        rc, qa = run_router(cfg, "--lane", "qa", "--complexity", "medium")
        self.assertEqual(rc, 0)
        self.assertEqual(qa["host"], "gemini")
        self.assertEqual(qa["model"], "gemini-pro")

        rc, rev = run_router(cfg, "--lane", "review")
        self.assertEqual(rc, 0)
        self.assertEqual(rev["host"], "claude")
        self.assertEqual(rev["model"], "opus")

    def test_quota_fallback_switches_provider(self) -> None:
        cfg = {
            "host": "hybrid",
            "hybrid_routing": {
                "default_host": "claude",
                "fallback_host": "codex",
                "lanes": {"build": {"host": "claude", "model": "sonnet"}},
            },
        }
        rc, res = run_router(cfg, "--lane", "build", "--complexity", "medium", "--quota-exceeded", "claude")
        self.assertEqual(rc, 0)
        self.assertTrue(res["fallback_used"])
        self.assertEqual(res["host"], "codex")
        self.assertEqual(res["model"], "gpt-6.1-sol")

    def test_quota_exceeded_without_fallback_halts(self) -> None:
        cfg = {"host": "claude"}
        rc, res = run_router(cfg, "--lane", "build", "--quota-exceeded", "claude")
        self.assertEqual(rc, 11)
        self.assertTrue(res["halted"])

    def test_custom_models_override(self) -> None:
        cfg = {
            "host": "gemini",
            "models": {"gemini": {"low": "gemini-2.5-flash", "medium": "gemini-2.5-pro", "high": "gemini-2.5-pro"}},
        }
        rc, res = run_router(cfg, "--lane", "build", "--complexity", "low")
        self.assertEqual(rc, 0)
        self.assertEqual(res["host"], "gemini")
        self.assertEqual(res["model"], "gemini-2.5-flash")


if __name__ == "__main__":
    unittest.main()
