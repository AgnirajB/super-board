---
name: super-calibrate
description: Built-in post-run skill calibration learner for super-board — reads a verified completion.json receipt (prepared by scripts/super-board-calibration.py), clusters recurring review findings, QA bounces, and user corrections, prefers structural fixes over reminders, and proposes or applies minimal targeted improvements only to explicitly whitelisted canonical SKILL.md files. Never edits product code, never stages or commits automatically. Use when calibration.enabled is true or when the user runs /super-calibrate on a completed run receipt.
---

# /super-calibrate — Bounded Post-Run Skill Calibration

One job: turn verified post-run evidence into concrete, high-signal improvements to your factory's skill instructions without widening scope or polluting unrelated files.

## Boundaries (strict)

- **Input:** ONLY the current run's `completion.json` receipt and its referenced `evidence_files` validated by `scripts/super-board-calibration.py`. Never scan personal chat history or other workspaces.
- **Writable targets:** ONLY existing canonical `SKILL.md` files explicitly listed in `calibration.allowed_skill_paths`.
- **Proposal-only destinations:** `AGENTS.md`, `CLAUDE.md`, new skills, scripts, and product code changes are NEVER edited here — emit them as proposals in the calibration report for human review or Backlog intake.
- **Git hygiene:** Never `git add`, `git commit`, or `git push`. The supervising host inspects `git diff` against `allowed_skill_paths` before accepting edits.

## Algorithm

1. **Validate receipt:** Confirm `scripts/super-board-calibration.py --config <cfg> --receipt <completion.json>` returned `ready`. If `skipped`, report the reason and stop.
2. **Read run evidence:** Inspect the receipt's `cards` (`reviewed_head_sha`, `merge_sha`) and sanitized `evidence_files` (review findings, bounce reasons, test/runtime receipts, explicit user corrections).
3. **Identify recurring failure modes:** Follow `skills/super-collect/references/correction-prevention.md` — ask *what permitted the mistake* (missing check, ambiguous rule, wrong localization rung, stale template) rather than adding vague "remember to..." reminders.
4. **Apply or propose:**
   - For each lesson whose fix belongs in an `allowed_skill_paths` file: make the smallest surgical edit and cite the exact receipt evidence (card `#N`, finding `R<k>`).
   - For lessons requiring code, guard hooks, `AGENTS.md`, or new skills: record them under **Approval Proposals** (ready for `/super-plan` or Backlog).
   - Drop one-off noise with a one-line justification.
5. **Write report:** Save `<run_dir>/calibration-report.md` listing:
   - `Existing-skill edits` (file + diff summary + witness)
   - `Dropped lessons` (and why)
   - `Approval proposals` (for human decision)
