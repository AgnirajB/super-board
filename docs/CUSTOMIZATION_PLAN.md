# Software Factory Exploration & Customization Plan

> **Repository explored:** `super-board` (v3.3.0)  
> **Goal:** Evaluate whether `super-board` can serve as the template for a personal, problem-statement-driven software factory, document its stages, agent types, and skills, and define a phased plan to improve and customize it.

---

## 1. Executive Verdict: Use `super-board` as a Template?

**Yes — strongly recommended.**

`super-board` is a mature, battle-tested autonomous software factory (~30 orchestration/guard scripts, 9 bundled skills, 2 dynamic workflows, 6 Python stdlib guard hooks, and 60+ offline safety tests). Building these reliability primitives from scratch is where most DIY agent factories fail:

- **Durable external state machine:** All state lives on a GitHub Projects v2 board (`Backlog → Ready → Building → QA → Review → Blocked → Done`). Runs survive Ctrl-C, crashes, and rate-limit pauses without holding multi-card state in LLM context.
- **Wave-based dependency planning:** Reads `## Blocked by` across cards, dispatches parallel waves sized by the dependency graph, and auto-sweeps `Blocked` cards back to `Ready` once blockers close.
- **True isolation & atomic merge safety:** Every Builder runs in its own git worktree under `.claude/worktrees/issue-N`. Nothing merges on GitHub's `mergeable` flag alone — `scripts/super-board-merge-gate.sh` takes an atomic `mkdir` lock, pins to the reviewed commit SHA, merges the latest base in a scratch worktree, runs `verify_commands`, and enforces `merge_policy` (size cap, human gates for money/auth/destructive schema, and migration rules).
- **Guardrails & API budget discipline:** Pre/PostToolUse hooks prevent secret leaks, out-of-repo deletions, bad worktree paths, and protected-branch pushes. GraphQL calls are budgeted (`super-board-card.sh`, `super-board-gh-guard.sh`, `super-board-github-read.py`).

**However, it is NOT turnkey for a custom problem-statement-to-code factory yet.** It has hardcoded author/stack assumptions, relies on external third-party skills for upstream problem-to-ticket planning and core worker disciplines, is tightly coupled to Claude Code's Workflow tool (with partial Codex support), and has no deploy stage yet. Section 4 outlines the exact changes needed.

---

## 2. Architecture Breakdown of `super-board`

### 2.1 End-to-End Stages

```mermaid
flowchart LR
  subgraph S0["Stage 0 · Problem Intake (External / Collector)"]
    idea["Raw Problem Statement"] -->|clear| grill["/grill-me → /to-spec → /to-tickets"]
    idea -->|foggy| way["/wayfinder → /to-spec → /to-tickets"]
    obs["Errors / PRs / Arch"] --> collect["/super-collect → Verifier → Findings Doc"]
    collect --> grill
  end

  subgraph S1["Stage 1 · Curation"]
    grill -->|"1–5 tickets"| fast["/implement-spec (single session, no QA)"]
    grill -->|"6+ tickets / walk-away"| backlog["Backlog"]
    backlog -->|"/super-board lint + Human"| ready["Ready"]
  end

  subgraph S2["Stage 2 · Autonomous Wave Loop (/super-board run)"]
    ready --> plan["Wave Planner & Dep Sweep"]
    plan --> preflight["Pre-flight (batch of 5)"]
    preflight -->|proceed| classify["Classify Router (kind + complexity)"]
    classify -->|bug / feature / untyped| build["Building (super-build)"]
    classify -->|label: qa| qa["QA (super-qa + pr-security-review)"]
    build --> qa
    qa -->|pass| review["Review (super-review)"]
    qa -->|fail / security finding| ready
    review -->|clean| gate{"Merge Gate (lock + verify_commands + policy)"}
    review -->|bounce| ready
    gate -->|green| done["Done (squash-merged)"]
    gate -->|human policy / migration| blocked["Blocked 🙋"]
    blocked -->|blockers closed / human 'done'| ready
  end

  subgraph S3["Stage 3 · Post-Run"]
    done --> cleanup["cleanup-wt.py (worktree/branch GC)"]
    done -.->|optional| cal["Calibration (external calibrate skill)"]
    done -.->|planned, not built| deploy["super-deploy (TBD)"]
  end
```

| Stage | Trigger / Component | What Happens |
|---|---|---|
| **0. Problem Intake** | `/grill-me`, `/wayfinder`, `/super-collect`, `/to-spec`, `/to-tickets` | Converts ideas or telemetry (Sentry, PostHog, GitHub issues, PR patterns, architecture audit, custom HTTP/CLI/MCP sources) into verified findings, a spec, and tickets. |
| **1. Board Curation** | `/super-board lint` + Human | Flags vague acceptance criteria (ACs) and oversized tickets; routes interactive clarification (`grilling`, `shape`, `clarify`) before automation starts. Human moves approved tickets `Backlog → Ready`. |
| **2. Wave Planning** | `scripts/super-board-wave-plan.sh`, `super-board-deps.sh`, `super-board-skills-ready.py` | Checks git cleanliness, usage quota, GitHub rate limits, and skill readiness; sweeps `Blocked → Ready` for resolved dependencies; builds the next parallel wave. |
| **3. Pre-flight** | `workflows/super-board-wave.js` (`Pre-flight` phase) + `super-board-preflight.sh` | Batched (5 cards/agent). Checks if a `Ready` card is already merged, already in flight, overlapping files with an open PR or another `Ready` card, or unclear. Verdicts: `proceed`, `hold`, `sequence`, `skipped`, `halted`. |
| **4. Classify (Router)** | `workflows/super-board-wave.js` (`Classify` phase) | Cheap model grades `kind` (`feature \| bug \| qa`) and `complexity` (`low \| medium \| high`) to select the worker model from the active ladder (`--low`, default `medium`, `--high`, or `--codex`). |
| **5. Build Lane** | `skills/super-build` | Creates `.claude/worktrees/issue-N`, loads label-routed skills (`ponytail`, `tdd`, `implement`/`diagnosing-bugs`/`codebase-design`, `verification-before-completion`, self `code-review`), makes the smallest safe change, opens a draft PR with marker-block body, moves card `Ready → Building → QA`. |
| **6. QA & Security Lane** | `skills/super-qa` + `skills/pr-security-review` | Verifies every AC, applies the 4-rung test localization ladder (Unit → Integration → E2E → File Gap), captures runtime evidence (screenshots/logs/HARs), and runs `pr-security-review` on the PR diff (high-confidence exploitable bugs fail QA). Moves `QA → Review` or bounces to `Ready` (capped by `rebuild_cap`). |
| **7. Review & Merge Gate** | `skills/super-review` + `scripts/super-board-merge-gate.sh` | Independent pass (forms hypotheses before reading Builder's summary), "Review remembers" (re-grades prior findings first on re-review), adversarial truth-check, `ponytail-review` (over-engineering never blocks alone), files deepening opportunities as `refactor` cards. Merges *only* through the locked merge gate, which enforces `verify_commands`, `merge_policy` (400-line cap, always-human for money/auth/destructive schema), and `migrations` rules. |
| **8. Post-Run & Learning** | `hooks/cleanup-wt.py` + `scripts/super-board-calibration.py` | Cleans merged worktrees/branches. Optionally prepares a bounded `completion.json` receipt and delegates post-run learning to an external `calibrate` skill on explicitly whitelisted `SKILL.md` files. |

---

### 2.2 Agent Types & Agentic Patterns

`super-board` implements all six canonical agentic patterns (orchestrator-workers, routing, prompt chaining, parallelization, evaluator-optimizer, autonomous loop) via specialized agent roles:

| Agent Role | Defined In | Model Tier | Responsibility & Boundaries |
|---|---|---|---|
| **Orchestrator** | `skills/super-board/SKILL.md`, `references/run-workflow.md` | Session model | Validates preconditions, plans waves, claims assignees, launches `super-board-wave`, reconciles. **Cardinal rule:** never writes product code or holds multi-card state. |
| **Pre-flight Agent** | `workflows/super-board-wave.js` | Sonnet (`--low`: Haiku) | Batch-checks 5 `Ready` cards at a time for duplicates, open-PR overlap, or ambiguity. Read-only code; may block/sequence cards. |
| **Classifier / Router** | `workflows/super-board-wave.js` | Haiku (`--high`: Sonnet; Codex: `gpt-6-luna`) | Reads issue body/comments and outputs `{kind, complexity}` JSON to route model tier. Writes no code. |
| **Builder (`super-build`)** | `skills/super-build/SKILL.md` | Ladder by complexity (Sonnet / Opus / Session) | Isolated worktree implementer. Writes code + tests, pushes branch, opens draft PR. Never merges. |
| **Tester (`super-qa`)** | `skills/super-qa/SKILL.md` | Ladder by complexity | Verifies ACs, writes missing tests at the lowest reproducing layer, captures runtime evidence, files off-ticket bugs (`source:qa`). |
| **PR Security Reviewer** | `skills/pr-security-review/SKILL.md` | Invoked inside QA | Audits PR diff against base for >80%-confidence exploitable vulnerabilities (injection, auth bypass, crypto/secrets, RCE). False-positive-filtered via parallel sub-tasks. |
| **Reviewer (`super-review`)** | `skills/super-review/SKILL.md` | Always Session model | Independent diff review, prior-finding verification, merge gate execution, refactor-card filing. Never pushes fixes unless explicitly authorized. |
| **Adversarial Truth-Checker** | `skills/super-review/SKILL.md` | Sub-agent (capped at 50 `gh` calls) | Stress-tests non-trivial diffs with a fixed verbatim brief; over-engineering findings are downgraded to non-blocking `Should fix`. |
| **Collector Verifier & Arch Finder** | `skills/super-collect/SKILL.md` | Fresh read-only sub-agents | One verifier per candidate (real? still happening? already fixed? duplicate?); one read-only architecture finder. |
| **UI Refine Swarm** | `skills/ui-refine-loop/SKILL.md`, `workflows/ui-refine-loop.js` | Standalone workflow | Parallel **Design Reviewer** + **Detector** → **Checker** (ranks ≤8 typed problems) → **Fixer** (chains Impeccable commands, verifies/reverts) → **Finish Reviewer**. |
| **Calibration Learner** | `skills/super-board/references/calibration.md` | External skill | Optional post-merge learning agent constrained to current-run evidence and an explicit `allowed_skill_paths` allowlist. |

---

### 2.3 Skills & Guard Hooks Inventory

#### Bundled Skills (9 total, under `skills/`)

| Category | Skill | Purpose |
|---|---|---|
| **User-invoked (5)** | `/super-board` | Five verbs: `onboard`, `lint`, `status`, `run`, `stop`. |
| | `/super-collect` | Multi-source problem discovery (Sentry, PostHog, GitHub, PRs, Architecture, Custom) → verified findings doc. |
| | `/ui-refine-loop` | Standalone visual critique → fix loop for a single route/component; ends in a draft PR. |
| | `/visual` | Generates self-contained single-file HTML recaps, plans, or interactive drill-down codebase/skill maps. |
| | `/git-sync` | Logical-change commits, merge-pull, conflict resolution, and safe non-force push. |
| **Board-invoked (4)** | `/super-build` | Builder lane worker (also supports legacy standalone headless mode). |
| | `/super-qa` | Tester lane worker (also supports standalone BFS route-crawler mode). |
| | `/super-review` | Reviewer lane worker (also supports standalone PR/branch review). |
| | `/pr-security-review` | High-confidence PR diff security pass (ported from Anthropic's `claude-code-security-review`). |

#### External Skill Dependencies (Critical Coupling)

`scripts/super-board-skills-ready.py` enforces real, host-visible `SKILL.md` files before dispatching workers:

- **Hard-required external skills (`mattpocock/skills`):** `diagnosing-bugs`, `tdd`, `implement`, `codebase-design`, `code-review` (plus `to-spec`, `to-tickets`, `implement-spec`, `grilling`, `ask-matt`, `resolving-merge-conflicts`, `domain-modeling`, `improve-codebase-architecture` for planning/lint/conditional paths).
- **Required/conditional testing & verification skills:** `verification-before-completion`, `testing-strategy`, `vitest`, `playwright-best-practices`.
- **Optional with fallbacks:** `ponytail:ponytail` / `ponytail:ponytail-review` (inline ladder fallback), `cloudflare/security-audit-skill` (whole-repo audit, manual only), `impeccable` (rubric fallback for `ui-refine-loop`), `calibrate` (opt-in post-run learning).

#### Guard Hooks (6 Python stdlib scripts under `hooks/`)

| Hook | Trigger | Protection |
|---|---|---|
| `guard-worktree-path.py` | `PreToolUse: Bash` | Blocks `git worktree add/move` outside `.claude/worktrees/`. |
| `guard-secrets.py` | `PreToolUse: Bash\|Read\|Grep` | Blocks reading/piping `.env*`, SSH keys, `.npmrc`, credential/service-account JSONs, `.pem`. |
| `guard-key-literals.py` | `Pre/PostToolUse: Edit\|Write\|Bash` | Blocks writing live-looking API keys into files; flags existing ones on disk. |
| `guard-delete-outside.py` | `PreToolUse: Bash` | Blocks `rm`, `find -delete`, `git clean` targeting outside `$CLAUDE_PROJECT_DIR`, `~`, or `/`. |
| `guard-protected-push.py` | `PreToolUse: Bash` (opt-in) | Blocks direct/force pushes to `main`, `master`, or configured `base_branch`. |
| `cleanup-wt.py` | `SessionStart` + merge gate | Safely removes merged worktrees/branches with a TSV recovery log. |

---

## 3. Gaps, Friction Points & Hardcoded Assumptions

Exploring the codebase revealed concrete areas that need cleanup or extension before using this as your own general-purpose software factory:

1. **Author & Repo Identity Hardcoding**
   - `get.sh` defaults `SUPER_BOARD_REPO` to `EricTechPro/super-board`.
   - `skills/super-build/SKILL.md`, `skills/super-review/SKILL.md`, `skills/super-qa/SKILL.md`, and `skills/super-board/references/onboard.md` contain hardcoded `Eric`, `EricTechPro`, and `erictech.ca` references (e.g., `Next: Eric` in PR/issue comments, fallback e2e email domain `erictech.ca`).
2. **Application & Stack Assumptions Leaked into Generic Skills**
   - `skills/super-review/SKILL.md` (lines 71–78) hardcodes app-specific rules (`clock.now()`, `numeric(12,2)`, `date` vs `timestamptz`, `AppError({ error_code, context })`, Zod-validated `jsonb`).
   - `skills/super-qa/SKILL.md` assumes Supabase Admin API auth bootstrap (`SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`), `client/src/routes.ts` as the route seed, and Vitest/Playwright as the default test runners.
   - `skills/git-sync/SKILL.md` has a hardcoded Supabase migration gate.
3. **Missing Native Problem-Statement-to-Tickets Stage**
   - `super-board` excels *after* tickets exist on a GitHub Project board, but delegates the entire upstream problem-solving funnel (`/grill-me` → `/wayfinder` → `/to-spec` → `/to-tickets`) to external Matt Pocock skills. If you want to feed a raw problem statement directly into your factory and watch it decompose, design, build, test, and review, this front door needs to be first-class and self-contained.
4. **Hard Dependency on External Skill Packs**
   - `scripts/super-board-skills-ready.py` halts the entire wave (exit 10) if `mattpocock-skills:*` or `verification-before-completion` are not installed on the host. This makes the template fragile across machines/hosts and locks testing mechanics to JS/TS (`vitest` + `playwright-best-practices`).
5. **Host & Model Lock-In**
   - Primary execution depends on Claude Code's `Workflow` tool (`workflows/super-board-wave.js`). Codex runs via headless `codex exec` (`scripts/super-board-codex-wave.sh`), OpenCode is unsupported, and Gemini/Antigravity runtimes are not yet integrated.
   - Model ladders are hardcoded in `workflows/super-board-wave.js` (`haiku`, `sonnet`, `opus`) and `scripts/super-board-codex-lane.sh` (`gpt-6-luna`, `gpt-6.1-sol`, `gpt-6-astra`) instead of being config-driven.
6. **Unbuilt Post-Merge Stages**
   - `docs/super-board/routing.md` explicitly notes `super-deploy` is planned but not built.
   - Post-run `calibration` (`scripts/super-board-calibration.py`) is fully scaffolded with safety checks, but ships no built-in `calibrate` skill.

---

## 4. Phased Customization & Improvement Plan

> **No code is modified in this step.** Below is the roadmap to transform this fork (`AgnirajB/super-board`) into your personal software factory.

### Phase 1: Rebrand, Parameterize & Clean Stack Leaks (Low Effort, High Clarity)
- **Identity parameterization:**
  - Update `get.sh` default `SUPER_BOARD_REPO` to `AgnirajB/super-board`.
  - Replace hardcoded `Next: Eric` / `EricTechPro` / `erictech.ca` across `skills/super-build/SKILL.md`, `skills/super-review/SKILL.md`, `skills/super-qa/SKILL.md`, and `skills/super-board/references/onboard.md` with a configurable `owner_handle` (falling back to `project.owner` or `git config user.name`).
- **Move app-specific conventions out of generic skills:**
  - Strip project-specific rules (`clock.now()`, `numeric(12,2)`, `AppError`, `client/src/routes.ts`) from `skills/super-review/SKILL.md` and `skills/super-qa/SKILL.md`; reference the target project's `AGENTS.md` / `config.json` instead.
  - Make auth bootstrap in `super-qa` and schema gating in `git-sync` pluggable via config (e.g., `qa.auth_bootstrap`, `git_sync.schema_gate`) rather than Supabase-only.

### Phase 2: Build a Native Problem-Statement-First Entry Stage (`super-plan`) (High Impact)
- **Create `skills/super-plan/`** as a first-class user-invoked skill (`You type`) so the factory works end-to-end from a single problem statement:
  1. **Intake & Clarification:** Structured interview (bounded questions with recommended defaults) to sharpen scope, constraints, non-goals, and acceptance criteria.
  2. **Architecture & Design Spec:** Explores the target codebase (read-only), produces a concise spec (`docs/specs/<slug>.md`) with module boundaries, data flow, and verification plan.
  3. **Tracer-Bullet Ticket Decomposition:** Breaks the spec into right-sized (<400 LOC) GitHub Issues with the exact `super-board` ticket contract (`## Problem`, `## Context`, `## Fix`, `## Acceptance Criteria`, `## Risk`, `## Blocked by`, type labels, and optional `Skills:`), then adds them directly to the board's `Backlog` (or `Ready` on explicit confirmation).
  4. **Fast-Path Option:** Allow running a small problem (1–3 tickets) through a single-wave supervised mode without forcing full multi-wave ceremony, while still keeping QA + Security + Review gates active.

### Phase 3: Self-Contained Skills & Multi-Stack Profiles (High Reliability)
- **Decouple from mandatory third-party packs:**
  - Add built-in inline fallbacks (just like `ponytail` already has in `scripts/super-board-skills-ready.py`) for core worker disciplines (`tdd`, `diagnosing-bugs`, `implement`, `codebase-design`, `code-review`, `verification-before-completion`), OR vendor lightweight equivalents under `skills/_core/`.
  - Keep external packs (`mattpocock/skills`, `impeccable`, `security-audit`) as **optional upgrades** rather than hard blockers.
- **Stack profiles in config (`stack_profile`):**
  - Support selectable profiles in `.claude/super-board/configs/<slug>.json` (e.g., `node-ts`, `python`, `go`, `fullstack`, `generic`) that automatically configure:
    - Test mechanics skills (`pytest` / `go test` / `vitest` / `playwright`)
    - Default `verify_commands`
    - Default `size_exclude` globs and migration globs
    - Route discovery & auth bootstrap hooks for QA.

### Phase 4: Configurable Model Ladders & Multi-Host Adapters (Medium–High Effort)
- **Config-driven model ladders:**
  - Move hardcoded model names out of `workflows/super-board-wave.js` and `scripts/super-board-codex-lane.sh` into `config.json` (`models.ladders.{low,medium,high}`) so you can swap models (Claude, Codex, Gemini, local/open models) without editing workflow code.
- **Host abstraction layer:**
  - Generalize `scripts/super-board-host.sh` and the wave dispatcher so new hosts (e.g., Gemini CLI / Antigravity subagents, OpenCode once its sandbox permissions mature, or a Python/Node orchestrator daemon) can plug into the exact same board state machine, `super-board-card.sh`, `super-board-wave-plan.sh`, and `super-board-merge-gate.sh`.

### Phase 5: Close the Loop — Deploy, Calibration & Observability (Optional / Iterative)
- **Built-in `calibrate` skill:**
  - Leverage the existing `scripts/super-board-calibration.py` receipt & allowlist framework by adding a lightweight `skills/super-calibrate/` skill that inspects post-run review findings and bounces, then proposes targeted improvements to `SKILL.md` / `AGENTS.md`.
- **Add `super-deploy` stage:**
  - Post-merge verification skill: deploy to staging/preview, run smoke tests/health checks, and surface a `Blocked 🙋` human gate for production promotion.
- **Run summary & telemetry:**
  - Hook `/visual recap` into wave completion to emit a single-file HTML dashboard summarizing cards merged, bounces, security findings, and estimated token/API spend per run.

---

## 5. Confirmed Decisions

All five design decisions have been confirmed and feed directly into [ARCHITECTURE_AND_EXECUTION_PLAN.md](ARCHITECTURE_AND_EXECUTION_PLAN.md):

1. **Primary Agent Host(s):** **Hybrid** — Claude Code, Codex CLI, and Gemini/Antigravity (with per-lane routing and quota fallback).
2. **Primary Tech Stack(s):** **Python, FastAPI, TypeScript, Next.js, React, Streamlit, Fullstack.**
3. **State Store Preference:** **GitHub Issues + GitHub Projects v2** as the durable state machine.
4. **Autonomy Level (Recommended & Adopted):** **Graduated Branch-Based Autonomy** — start every new repo with `merge_policy.default: "human"` for the first 3–5 cards, then graduate to auto-merge into `staging` on green `verify_commands` (≤ 400 lines, with `always_human` gates for money, auth, destructive schema, CI/infra, and secrets) while keeping `staging → main` (prod) always human-gated.
5. **External Skill Packs:** **Approved** — keep `mattpocock/skills`, `cloudflare/security-audit-skill`, `ponytail`, and `impeccable` as supported external skills, extended with Python/FastAPI/Streamlit testing skills in the readiness registry.
