# /super-calibrate

Built-in post-run learning skill for `super-board`.

Plugs directly into `scripts/super-board-calibration.py` when `calibration.enabled: true` is set in your board config. Reads only the current run's verified `completion.json` receipt, clusters recurring review/QA findings, applies surgical edits strictly to `calibration.allowed_skill_paths`, and writes a reviewable `calibration-report.md` without committing.
