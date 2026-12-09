# /super-plan

Problem-statement-first entry stage for `super-board`.

Turns a raw idea, PRD, or engineering problem into:
1. A concise architecture spec (`docs/specs/<slug>.md`), and
2. Right-sized (<400 LOC) tracer-bullet GitHub Issues with checkable acceptance criteria and `## Blocked by` dependency links filed onto your GitHub Project `Backlog`.

## Usage

```text
/super-plan "Build a FastAPI webhook ingestion service with retry queue and Streamlit status view"
/super-plan docs/prd/billing-v2.md
/super-plan docs/super-board/findings/collect-2026-12-09.md
```

Dry-run by default: previews the spec and ticket breakdown before creating GitHub Issues. Composes with `mattpocock-skills` (`/grill-me`, `/to-spec`, `/to-tickets`) when installed, and works standalone using its built-in templates.
