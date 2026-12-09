---
name: super-deploy
description: Post-merge delivery stage for super-board — verifies the base branch (staging) is green, runs staging deployment and smoke/health checks, and prepares a human-gated promotion PR from staging to main (production). Never deploys directly to production without explicit human approval. Use when the user says "/super-deploy", "deploy staging", "promote to prod", or wants to ship merged board work.
---

# /super-deploy — Staging Verification & Human-Gated Prod Promotion

One job: verify merged work on `staging`, prove it healthy with smoke checks, and hand a clean promotion PR (`staging → main`) to a human gate.

**Cardinal rule:** `/super-deploy` may deploy and smoke-test **staging/preview** environments configured in `deploy.staging_command`, but **never auto-merges or auto-deploys to production (`main`)**. Production promotion always lands as a human-gated PR with evidence.

## Workflow (4 steps)

### 1. Pre-flight & base verification
1. Load the active board config (`.claude/super-board/active` → `.claude/super-board/configs/<slug>.json`).
2. Confirm clean git state, `git fetch origin`, and verify no in-flight workers are running (`super-board status`).
3. Run the repo's `verify_commands` against `origin/<base_branch>` (typically `staging`). Any failure halts immediately.

### 2. Staging deploy
- If `deploy.staging_command` is configured, run it and capture output/URL.
- If staging deploys automatically on push to `staging` (e.g., Vercel, Railway, Fly, GitHub Actions), check the latest workflow/deployment status via `gh run list --branch <base_branch> --limit 3` and wait for green.

### 3. Smoke & health verification
- Run `deploy.smoke_commands` (if configured) and/or check `deploy.staging_health_url` (HTTP 200 + expected payload).
- For `python-fastapi`: verify `/health` or `/openapi.json` responds 200.
- For `ts-nextjs-react` / `streamlit`: verify root URL renders without 5xx or console/runtime errors.
- Record all command outputs, timestamps, and commit SHA.

### 4. Production promotion gate (`staging → main`)
1. Summarize commits since `origin/main` (`git log origin/main..origin/<base_branch> --oneline`), linked closed issues, migrations included, and staging smoke evidence.
2. Open or update the release PR (`--base main --head <base_branch>`) with:
   - Staging commit SHA & smoke test receipt
   - List of merged PRs / issues
   - Explicit migration & rollback notes (flagging any `always_human` changes: money, auth, destructive schema, `infra_ci`)
3. Stop and hand off to `<owner_handle>` (`🙋 human-gated`). Never merge to `main` automatically.
