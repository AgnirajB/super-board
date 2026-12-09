---
name: super-plan
description: Problem-statement-first entry stage for super-board — takes a raw idea, PRD, or engineering problem, scans the target repo read-only, runs bounded clarification (or delegates to mattpocock-skills:grilling), writes a concise architecture spec (docs/specs/<slug>.md), decomposes it into right-sized (<400 LOC) tracer-bullet GitHub Issues with acceptance criteria and Blocked-by dependencies, and files them onto the GitHub Project Backlog. Use when the user says "/super-plan", "plan this problem", "turn this problem statement into tickets", or wants to feed a new problem into the software factory.
---

# /super-plan — Problem Statement → Spec → Board Tickets

One job: turn a raw problem statement into an architecture spec and clean, executable GitHub Project tickets ready for `super-board lint` and `super-board run`.

**Read-only on application code:** `/super-plan` never edits application source files. It writes only `docs/specs/<slug>.md` and (on confirmation) creates GitHub Issues + adds them to the board's `Backlog` column.

## Inputs

Accept any of:
- A plain-text problem statement or feature request
- A path to a PRD, RFC, or notes file
- A findings doc from `/super-collect`

## Workflow (5 steps)

### 1. Context scan (read-only)
1. Locate the active board config (`.claude/super-board/active` → `.claude/super-board/configs/<slug>.json`).
2. Read `AGENTS.md` / `CLAUDE.md`, `stack_profile` (or run `python3 .claude/bin/super-board-setup.py detect-stack --root .`), and the relevant modules in the codebase.
3. Produce a 1-paragraph context summary: stack, existing boundaries/seams, and verification commands.

### 2. Bounded clarification (at most 6 questions)
- If `mattpocock-skills:grilling` is installed and the problem is ambiguous, use its structured questioning pattern (numbered questions with a recommended default under each; "you pick" accepts defaults).
- Never ask what the codebase already answers.
- Lock down: **goal**, **non-goals**, **user/API contracts**, **data/migration impact**, and **human-gate risks** (money, auth, destructive schema, CI/infra).

### 3. Write the architecture spec
- If `mattpocock-skills:to-spec` is installed, you may delegate spec drafting to it; otherwise follow [`references/spec-template.md`](references/spec-template.md).
- Save to `docs/specs/<slug>.md` (dry-run by default: show the spec outline and ask before writing unless `--yes` was passed).
- Include explicit **verification expectations** matching the repo's `stack_profile` (`pytest` / `FastAPI TestClient` / `AppTest` / `vitest` / `playwright`).

### 4. Decompose into tracer-bullet tickets
- Cut the spec into small, independently shippable vertical slices (each target PR **≤ 400 changed lines** so it stays eligible for `merge_policy.auto_max_lines`).
- Follow [`references/ticket-checklist.md`](references/ticket-checklist.md) and `skills/super-board/references/writing-standard.md` § 3:
  - Sections: `## Problem`, `## Context`, `## Fix`, `## Acceptance Criteria`, `## Risk`, `## Blocked by`.
  - Labels: one type label (`feature`, `bug`, `qa`, `refactor`, `ux`, `tests`, `docs`) plus risk labels when applicable (`auth`, `money`, `schema`, `infra`).
  - Order dependencies cleanly with `## Blocked by` referencing `#<N>` so `super-board-wave-plan.sh` can parallelize independent slices and sequence dependent ones automatically.

### 5. File & route (scale fork)
1. Dry-run preview: print the ticket table (`#`, `Title`, `Label`, `Est. LOC`, `Blocked by`, `Risk`) and ask for confirmation before creating GitHub Issues.
2. On confirm: create each issue via `gh issue create`, add it to the configured GitHub Project's `Backlog` column via `.claude/bin/super-board-card.sh`, and resolve `## Blocked by` placeholders to real issue numbers.
3. Route by ticket count:
   - **1–3 tickets:** offer `/implement-spec docs/specs/<slug>.md` (fast single-session path) **or** move to `Ready` and run `/super-board run` (full Build → QA + Security → Review gates).
   - **4+ tickets:** recommend `/super-board lint`, move approved cards `Backlog → Ready`, then `/super-board run`.
