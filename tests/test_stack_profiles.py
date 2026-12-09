#!/usr/bin/env python3
"""Offline tests for Milestone 1 & 2: stack profiles, infra_ci merge gate, and rebranding."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SETUP = ROOT / "scripts" / "super-board-setup.py"
POLICY = ROOT / "scripts" / "super-board-merge-policy.py"
PROFILES_JSON = ROOT / "skills" / "super-board" / "references" / "stack-profiles.json"


def run_detect(target: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, str(SETUP), "detect-stack", "--root", str(target)],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


class StackProfileTests(unittest.TestCase):
    def test_profiles_reference_valid_json(self) -> None:
        data = json.loads(PROFILES_JSON.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 1)
        for key in ("python-fastapi", "ts-nextjs-react", "streamlit", "fullstack", "generic"):
            self.assertIn(key, data["profiles"])

    def test_detect_python_fastapi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "pyproject.toml").write_text('[project]\ndependencies = ["fastapi", "uvicorn"]\n')
            res = run_detect(p)
            self.assertEqual(res["stack_profile"], "python-fastapi")
            self.assertIn("pytest", res["test_mechanics"])
            self.assertTrue(any("pytest" in c for c in res["verify_commands"]))

    def test_detect_streamlit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "requirements.txt").write_text("streamlit>=1.38.0\npandas\n")
            (p / "streamlit_app.py").write_text("import streamlit as st\n")
            res = run_detect(p)
            self.assertEqual(res["stack_profile"], "streamlit")
            self.assertIn("pytest", res["test_mechanics"])
            self.assertIn("streamlit-apptest", res["test_mechanics"])

    def test_detect_ts_nextjs_react(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "package.json").write_text(json.dumps({
                "dependencies": {"next": "15.0.0", "react": "19.0.0"},
                "devDependencies": {"typescript": "5.6.0"},
                "scripts": {"typecheck": "tsc --noEmit", "test": "vitest run", "build": "next build"},
            }))
            res = run_detect(p)
            self.assertEqual(res["stack_profile"], "ts-nextjs-react")
            self.assertIn("vitest", res["test_mechanics"])
            self.assertIn("npm run typecheck && npm test && npm run build", res["verify_commands"])

    def test_detect_fullstack_monorepo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "backend").mkdir()
            (p / "backend" / "requirements.txt").write_text("fastapi\nuvicorn\npytest\n")
            (p / "frontend").mkdir()
            (p / "frontend" / "package.json").write_text(json.dumps({
                "dependencies": {"next": "15.0.0", "react": "19.0.0"},
                "scripts": {"typecheck": "tsc --noEmit", "test": "vitest run"},
            }))
            res = run_detect(p)
            self.assertEqual(res["stack_profile"], "fullstack")
            self.assertEqual(res["stack"]["backend"], "python-fastapi")
            self.assertEqual(res["stack"]["frontend"], "ts-nextjs-react")
            self.assertIn("cd backend && ruff check . && pytest", res["verify_commands"])
            self.assertIn("cd frontend && npm run typecheck && npm test", res["verify_commands"])

    def test_detect_generic_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = run_detect(Path(tmp))
            self.assertEqual(res["stack_profile"], "generic")
            self.assertEqual(res["verify_commands"], [])

    def test_merge_policy_gates_infra_ci(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            cfg = p / "cfg.json"
            meta = p / "meta.json"
            diff = p / "diff.patch"
            cfg.write_text(json.dumps({"host": "claude", "merge_policy": {"default": "auto"}}))
            meta.write_text(json.dumps({
                "labels": [],
                "files": [{"path": ".github/workflows/deploy.yml", "additions": 5, "deletions": 1}],
                "additions": 5,
                "deletions": 1,
                "body": "",
            }))
            diff.write_text("+++ b/.github/workflows/deploy.yml\n+name: deploy\n")
            proc = subprocess.run(
                [sys.executable, str(POLICY), "--config", str(cfg), "--meta", str(meta), "--diff", str(diff)],
                capture_output=True,
                text=True,
                check=True,
            )
            res = json.loads(proc.stdout)
            categories = [h["category"] for h in res["human"]]
            self.assertIn("infra_ci", categories)

    def test_no_hardcoded_author_in_generic_lane_skills(self) -> None:
        for rel in ("skills/super-build/SKILL.md", "skills/super-qa/SKILL.md", "skills/super-review/SKILL.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("Next: Eric", text, f"hardcoded owner in {rel}")
            self.assertNotIn("erictech.ca", text, f"hardcoded domain in {rel}")
        get_sh = (ROOT / "get.sh").read_text(encoding="utf-8")
        self.assertIn("AgnirajB/super-board", get_sh)


if __name__ == "__main__":
    unittest.main()
