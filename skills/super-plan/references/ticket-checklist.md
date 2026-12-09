# Ticket Decomposition Checklist

Before creating GitHub Issues from a spec, verify every ticket against this checklist:

1. **Size cap:** Estimated diff ≤ 400 changed lines (excluding lockfiles/generated/migrations) so it stays eligible for `merge_policy.auto_max_lines`. Split larger slices vertically.
2. **Required sections (`writing-standard.md` § 3):**
   - `## Problem`
   - `## Context` (exact files, modules, and links to `docs/specs/<slug>.md`)
   - `## Fix` (smallest safe implementation approach)
   - `## Acceptance Criteria` (2–6 observable, test-assertable checkboxes; no vague wording like "works well" or "clean UI")
   - `## Risk` (door type + blast radius + human-gate flag if money/auth/schema/infra)
   - `## Blocked by` (`None` or `- #<N> — <why>`)
3. **Type label:** Exactly one primary routing label (`feature`, `bug`, or `qa`; optional secondary `refactor`, `ux`, `tests`, `docs`).
4. **Independence:** Two tickets touching the same core file should either be merged (if still <400 LOC) or explicitly sequenced via `## Blocked by` to prevent merge-gate rebases.
5. **No interactive ambiguity:** Every judgment call is settled in the ticket or spec so unattended `super-build` workers never stall.
