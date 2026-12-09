# Software Factory Architecture & Execution Plan

> **Template base:** `AgnirajB/super-board` (forked from v3.3.0)  
> **Status:** Architecture & execution blueprint (pre-implementation)  
> **Companion doc:** [CUSTOMIZATION_PLAN.md](CUSTOMIZATION_PLAN.md)

---

## 1. Confirmed Requirements & Design Principles

| Dimension | Confirmed Choice | Architectural Implication |
|---|---|---|
| **Agent Hosts** | **Hybrid** (Claude Code, Codex CLI, Gemini/Antigravity) | Decouple the wave control plane from any single CLI. Introduce a unified host-adapter & per-lane provider router with quota fallback. |
| **Tech Stacks** | **Python, FastAPI, TypeScript, Next.js, React, Streamlit, Fullstack** | Replace hardcoded JS/Supabase assumptions with declarative `stack_profile` presets covering `pytest`, `AppTest`, `vitest`, `playwright`, `ruff`/`mypy`, `tsc`, and pluggable QA auth bootstrap. |
| **State Store** | **GitHub Issues + GitHub Projects v2** | Keep `super-board`'s existing 7-column board (`Backlog · Ready · Building · QA · Review · Blocked · Done`), `super-board-card.sh`, and GraphQL rate-limit discipline intact. |
| **Autonomy Model** | **Graduated Branch-Based Autonomy** (recommended) | Start new repos in `human` merge mode (first 3–5 cards), then graduate to auto-merge into `staging` on green `verify_commands` (≤ 400 LOC + `always_human` risk gates), while `staging → main` remains human-gated. |
| **External Skills** | **Approved** (`mattpocock/skills`, `cloudflare/security-audit-skill`, `ponytail`, `impeccable`) | Keep the existing external skill ecosystem as first-class dependencies; extend `super-board-skills-ready.py` with Python/FastAPI/Streamlit skills and stack-aware resolution. |

### Recommended Autonomy Policy (Graduated Trust)

1. **Stage A — Calibration / New Repo (first 3–5 cards):**
   - `base_branch: "staging"`, `merge_policy.default: "human"`, `guard-protected-push` enabled for `main`.
   - You review the first few PRs to validate that `verify_commands`, QA evidence, and Review hypotheses match your bar.
2. **Stage B — Steady-State Autonomous Delivery (default target):**
   - `base_branch: "staging"`, `merge_policy.default: "auto"`, `auto_max_lines: 400`.
   - **Always-human gates** (`Blocked 🙋`): money/billing, auth/permissions, destructive DB migrations (`DROP`/`TRUNCATE`/`RENAME`), CI/CD & infra changes (`.github/workflows/**`, `Dockerfile`, `terraform/**`), secrets/env templates, and PRs > 400 changed lines.
   - **Production promotion (`staging → main`)**: always human-approved via release PR or `super-deploy`.

---

## 2. Target System Architecture

```mermaid
flowchart TB
  subgraph L1["Layer 1 · Problem-Statement Front Door"]
    PS["Problem Statement / Spec / Idea"] --> SP["/super-plan (new)"]
    OBS["Sentry · PostHog · GitHub · PRs · Arch"] --> SC["/super-collect"]
    SP -->|"Clarify → Spec → Tracer-Bullet Tickets"| GH
    SC -->|"Verified Findings → /to-spec → /to-tickets"| GH
  end

  subgraph L2["Layer 2 · Durable State & Control Plane (Host-Agnostic)"]
    GH[("GitHub Issues + Projects v2\nBacklog · Ready · Building · QA · Review · Blocked · Done")]
    PLAN["super-board-wave-plan.sh\n(deps, blocked sweep, stranded recovery)"]
    READY["super-board-skills-ready.py\n+ super-board-verification-ready.py"]
    GATE["super-board-merge-gate.sh\n(mkdir lock, SHA pin, verify_commands, merge_policy)"]
    GH <--> PLAN
    PLAN --> READY
  end

  subgraph L3["Layer 3 · Hybrid Execution Plane"]
    ROUTER["Hybrid Wave Dispatcher & Lane Router\n(per-lane host/model selection + quota fallback)"]
    subgraph ADAPTERS["Host Adapters (same JSON I/O contract)"]
      A1["Claude Code\n(Workflow / claude -p)"]
      A2["Codex CLI\n(codex exec)"]
      A3["Gemini / Antigravity\n(gemini / agy adapter)"]
    end
    READY --> ROUTER
    ROUTER --> A1 & A2 & A3
  end

  subgraph L4["Layer 4 · Stack-Aware Lane Workers (Isolated Git Worktrees)"]
    PF["Pre-flight Agent\n(batch of 5: overlap/dup/readiness)"]
    CL["Classify Router\n(kind + complexity)"]
    B["Builder (super-build)\nstack_profile + TDD + ponytail"]
    Q["Tester (super-qa)\nlocalization ladder + pr-security-review"]
    R["Reviewer (super-review)\nhypotheses + review-memory + truth-check"]
    A1 & A2 & A3 --> PF --> CL --> B --> Q --> R --> GATE
  end

  subgraph L5["Layer 5 · Safety Guards & Post-Run Loop"]
    HOOKS["Guard Hooks\n(worktree, secrets, key-literals, delete-outside, protect-main, cleanup-wt)"]
    CAL["/super-calibrate (optional post-merge skill refinement)"]
    DEP["/super-deploy (staging smoke + prod human gate)"]
    VIS["/visual recap (HTML wave report)"]
    GATE -->|merged| CAL & DEP & VIS
  end
```

### Architectural Separation of Concerns

1. **Control Plane stays 100% deterministic & host-agnostic:** Bash + Python stdlib scripts (`super-board-card.sh`, `super-board-wave-plan.sh`, `super-board-deps.sh`, `super-board-merge-gate.sh`, `super-board-github-read.py`, `super-board-skills-ready.py`) own all board reads/writes, dependency graphs, locks, and merge verification. No LLM ever bypasses these scripts.
2. **Execution Plane is pluggable via one JSON contract:** Every host adapter (Claude, Codex, Gemini/Antigravity) consumes the same wave input (`{configPath, cards, tier}`) and returns the exact same reconciliation payload (`{cards: [{number, finalStatus, lastLane, column, detail, prUrl, priorFindings, lanesRun}], halted}`).
3. **Stack Profiles isolate framework specifics from core skills:** Core lane prompts (`super-build`, `super-qa`, `super-review`) remain stack-neutral; project-specific test runners, linters, route discovery, auth bootstrap, and conventions come from `stack_profile` + the target repo's `AGENTS.md`.

---

## 3. Component Deep-Dives

### 3.1 Hybrid Host & Per-Lane Routing (`Layer 3`)

Today, `super-board` has two separate dispatchers: `workflows/super-board-wave.js` (Claude Workflow tool) and `scripts/super-board-codex-wave.sh` (Python `ThreadPoolExecutor` spawning `codex exec`).

**Target Design:**
1. **Extend `scripts/super-board-host.sh`** to detect `claude`, `codex`, `gemini` (Gemini CLI / Antigravity), and `opencode` (with `SUPER_BOARD_HOST` override and `config.host` fallback).
2. **Generalize `scripts/super-board-codex-wave.sh` → `scripts/super-board-wave-dispatch.py`** as the unified multi-host wave runner:
   - Reads `hybrid_routing` from `config.json`.
   - Delegates each lane invocation to `scripts/super-board-lane.sh --host <provider> --model <model> ...`, which dispatches to pluggable lane runners:
     - `scripts/lanes/run-claude.sh` (`claude -p` or in-session Workflow when native)
     - `scripts/lanes/run-codex.sh` (`codex exec`)
     - `scripts/lanes/run-gemini.sh` (Gemini CLI / Antigravity headless runner)
3. **Per-Lane Provider Routing & Quota Fallback:**
   - Example default hybrid split:
     - `preflight` / `classify`: cheap fast model (`haiku`, `gpt-6-luna`, or `gemini-flash`)
     - `build`: `codex` or `claude` (medium/high ladder by complexity)
     - `qa`: `claude` or `gemini` (strong multimodal/screenshot inspection for UI & Streamlit/Next.js)
     - `review`: `claude` (Opus/session) or `gemini` (Pro) — **cross-provider review** (e.g., Codex builds, Claude/Gemini reviews) reduces correlated blind spots!
   - **Quota fallback:** If `super-board-usage.sh check` reports primary provider ≥ `usage_pause_pct`, optionally spill eligible lanes to the configured `fallback_host` instead of pausing the entire factory.

### 3.2 Native Problem-Statement Front Door (`skills/super-plan`)

Bridges raw problem statements directly into `super-board` while still composing cleanly with `mattpocock/skills` (`/grill-me`, `/to-spec`, `/to-tickets`):

1. **Input:** A problem statement (text prompt, PRD markdown, or architecture goal).
2. **Step 1 — Context Scan (read-only):** Reads `AGENTS.md`, `stack_profile`, repo structure, and existing patterns.
3. **Step 2 — Sharp Clarification:** Runs bounded Q&A (≤ 6 questions with recommended defaults; delegates to `mattpocock-skills:grilling` when installed) to lock down scope, non-goals, edge cases, and success metrics.
4. **Step 3 — Spec Generation:** Produces `docs/specs/<slug>.md` (problem, architecture/modules, data contracts, security/migration risks, verification plan) via `/to-spec` or built-in template.
5. **Step 4 — Tracer-Bullet Decomposition:** Cuts the spec into right-sized (<400 LOC) GitHub Issues following `writing-standard.md` §3 (`Problem · Context · Fix · Acceptance Criteria · Risk · Blocked by`), sets `bug`/`feature`/`qa` labels, links dependencies, and adds cards to `Backlog` (or `Ready` on explicit user confirmation).
6. **Step 5 — Scale Fork:**
   - **1–3 tickets:** Offer either fast-path `/implement-spec` OR single-wave `super-board run` (with full QA + Security + Review).
   - **4+ tickets:** Route directly to `super-board lint` → `super-board run`.

### 3.3 Stack Profiles (`config.stack_profile`)

Each target repo declares one `stack_profile` (or `fullstack` composing backend + frontend) in `.claude/super-board/configs/<slug>.json`:

| Profile | Default `verify_commands` | Test Localization Ladder (Unit → Integration → E2E) | Route / Surface Discovery | Lint & Type Checks |
|---|---|---|---|---|
| `python-fastapi` | `ruff check . && mypy . && pytest` | 1. Pure function (`pytest`) → 2. FastAPI `TestClient` / `httpx.AsyncClient` + test DB (`pytest`) → 3. OpenAPI / live HTTP smoke | FastAPI `app.routes` / `APIRouter` files | `ruff`, `mypy` or `pyright` |
| `ts-nextjs-react` | `npm run typecheck && npm run lint && npm test && npm run build` | 1. Pure TS/hook (`vitest`) → 2. Component/API route (`vitest` + Testing Library) → 3. Browser (`playwright`) | `app/**/page.tsx`, `pages/**`, `src/routes/**` | `tsc --noEmit`, `eslint` |
| `streamlit` | `ruff check . && pytest` | 1. Pure logic (`pytest`) → 2. `streamlit.testing.v1.AppTest` (fast headless widget/state test) → 3. Browser visual/layout (`playwright`) | `app.py`, `pages/*.py`, `st.navigation` | `ruff`, `mypy` |
| `fullstack` | Backend verify + Frontend verify (both must pass) | Backend: `pytest` + `TestClient`; Frontend: `vitest`/`AppTest`; Cross-boundary: `playwright` against running backend+frontend | Combined backend OpenAPI + frontend routes | Both toolchains |

**QA Auth Bootstrap (Pluggable):** Replace hardcoded Supabase Admin API calls in `skills/super-qa/SKILL.md` with `qa.auth_bootstrap`:
- `strategy`: `"none"` | `"script"` (path to repo-local auth helper) | `"env-login"` (POST login endpoint with test creds) | `"supabase"` (opt-in legacy).

### 3.4 Target `config.json` Schema Extensions

```json
{
  "version": 2,
  "owner_handle": "AgnirajB",
  "project": { "owner": "AgnirajB", "title": "My App Factory", "number": 1 },
  "base_branch": "staging",
  "stack_profile": "fullstack",
  "stack": {
    "backend": "python-fastapi",
    "frontend": "ts-nextjs-react"
  },
  "host": "hybrid",
  "hybrid_routing": {
    "default_host": "claude",
    "fallback_host": "codex",
    "lanes": {
      "preflight": { "host": "claude", "model": "haiku" },
      "classify":  { "host": "claude", "model": "haiku" },
      "build":     { "host": "codex",  "tier": "medium" },
      "qa":        { "host": "claude", "tier": "medium" },
      "review":    { "host": "claude", "model": "opus" }
    }
  },
  "models": {
    "claude": { "low": "haiku", "medium": "sonnet", "high": "opus" },
    "codex":  { "low": "gpt-6-luna", "medium": "gpt-6.1-sol", "high": "gpt-6-astra" },
    "gemini": { "low": "gemini-flash", "medium": "gemini-pro", "high": "gemini-pro" }
  },
  "verify_commands": [
    "cd backend && ruff check . && pytest",
    "cd frontend && npm run typecheck && npm test && npm run build"
  ],
  "merge_policy": {
    "default": "auto",
    "auto_max_lines": 400,
    "always_human": {
      "money": true,
      "auth": true,
      "schema": true,
      "infra_ci": true
    }
  },
  "qa": {
    "auth_bootstrap": { "strategy": "none", "script": null }
  }
}
```

---

## 4. Phased Execution Roadmap

Every milestone below is scoped to be independently testable against the existing offline test suite (`bash tests/run-safety.sh`).

### Milestone 1 — Rebrand, Owner Parameterization & Stack Cleanup
- **Files to edit:**
  - `get.sh` (default `SUPER_BOARD_REPO` → `AgnirajB/super-board`)
  - `skills/super-build/SKILL.md`, `skills/super-qa/SKILL.md`, `skills/super-review/SKILL.md`, `skills/super-board/references/onboard.md`, `skills/super-board/references/config-schema.json`
  - `skills/git-sync/SKILL.md` (make Supabase gate opt-in via config/detection rather than unconditional)
- **Changes:**
  - Replace hardcoded `Eric` / `EricTechPro` / `erictech.ca` with `owner_handle` (resolved from config → `project.owner` → git user).
  - Remove hardcoded app conventions (`clock.now()`, `numeric(12,2)`, `client/src/routes.ts`) from generic skills; point workers to target `AGENTS.md`.
  - Make `super-qa` auth bootstrap config-driven (`qa.auth_bootstrap`).
- **Verification:** Existing `bash tests/run-safety.sh` passes + new grep test ensuring zero hardcoded `EricTechPro` / `Next: Eric` in generic skills.

### Milestone 2 — Stack Profiles (`python-fastapi`, `ts-nextjs-react`, `streamlit`, `fullstack`)
- **Files to add/edit:**
  - `skills/super-board/references/stack-profiles.json` (declarative profile definitions)
  - `scripts/super-board-setup.py` & `skills/super-board/references/onboard.md` (auto-detect stack from `pyproject.toml`, `requirements.txt`, `package.json`, `next.config.*`, `streamlit` imports during onboard; populate `verify_commands`, `size_exclude`, and `stack_profile`)
  - `scripts/super-board-skills-ready.py` & `skills/super-build/references/decision-policy.md` (stack-aware test mechanics resolution: `pytest`, `streamlit-apptest`, `vitest`, `playwright-best-practices`)
  - `scripts/super-board-merge-policy.py` (add `infra_ci` human-gate category for `.github/workflows/**`, `Dockerfile*`, `docker-compose*`, IaC files)
- **Verification:** Unit tests in `tests/test_stack_profiles.py` covering auto-detection and readiness resolution for all 4 profiles.

### Milestone 3 — Native Problem-Statement Entry Skill (`skills/super-plan`)
- **Files to add/edit:**
  - `skills/super-plan/SKILL.md`, `skills/super-plan/README.md`, `skills/super-plan/references/spec-template.md`, `skills/super-plan/references/ticket-checklist.md`
  - `skills/families.json` (register `super-plan` under `you_type`; run `scripts/super-board-readme-sync.py`)
  - `docs/super-board/routing.md` (update entry routing to lead with `/super-plan`)
- **Verification:** `tests/test_readme_sync.sh`, `tests/test_writing_format.py`, and a dry-run test verifying ticket format compliance (`Problem · Context · Fix · Acceptance Criteria · Risk · Blocked by`).

### Milestone 4 — Hybrid Multi-Host Execution Plane
- **Files to add/edit:**
  - `scripts/super-board-host.sh` (add `gemini` / `antigravity` detection alongside `claude`, `codex`, `opencode`)
  - `scripts/super-board-wave-dispatch.py` (unified multi-host wave orchestrator generalized from `super-board-codex-wave.sh`, supporting per-lane provider routing + quota fallback)
  - `scripts/lanes/run-claude.sh`, `scripts/lanes/run-codex.sh`, `scripts/lanes/run-gemini.sh` (standardized lane adapters)
  - `workflows/super-board-wave.js` (read model ladders from `config.models` instead of hardcoded constants)
  - `docs/hosts.md` (document hybrid routing and Gemini/Antigravity host setup)
- **Verification:** Offline contract tests using fake CLI stubs (matching `tests/fixtures/fake_codex.py`) verifying cross-provider waves (e.g., Codex Build → Claude QA → Gemini Review) and quota fallback.

### Milestone 5 — Graduated Autonomy & Onboard Defaults
- **Files to edit:**
  - `scripts/super-board-setup.py` & `skills/super-board/references/onboard.md` (add "Bootstrap vs. Steady-State" policy preset in Step 6 Policies; default new repos to `staging` base branch + `human` merge for first run, with one-command upgrade to `auto` on `staging`)
  - `scripts/super-board-status.py` (display current autonomy mode, active host/routing table, and merged-card count toward graduation)
- **Verification:** `tests/test-setup.sh`, `tests/test-merge-gate.sh`, `tests/test_status_parse.py`.

### Milestone 6 — Closing the Loop (`super-calibrate`, `super-deploy`, Wave Visuals)
- **Files to add:**
  - `skills/super-calibrate/SKILL.md` (built-in learner wired to `scripts/super-board-calibration.py` receipts)
  - `skills/super-deploy/SKILL.md` (staging deploy + health/smoke verification + `Blocked 🙋` prod promotion gate)
  - Optional post-wave `/visual recap` hook emitting an HTML summary per completed wave.
- **Verification:** `tests/test_calibration.py` + dry-run deploy smoke tests.

---

## 5. Recommended Execution Order

1. **Start with Milestone 1 + Milestone 2** — gives you a clean, rebranded, Python/FastAPI/Next.js/React/Streamlit-ready factory immediately usable on your own repos.
2. **Next: Milestone 3 (`super-plan`)** — unlocks the full "problem statement → spec → tickets → Build → QA → Review → Merge" workflow.
3. **Then: Milestone 4 (Hybrid Host Dispatcher) + Milestone 5 (Graduated Autonomy)** — enables mixing Claude Code, Codex CLI, and Gemini/Antigravity across lanes.
4. **Finally: Milestone 6** — adds self-improvement (`super-calibrate`) and delivery (`super-deploy`) once you have real runs under your belt.
