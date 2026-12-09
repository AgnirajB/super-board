# Spec Template (`docs/specs/<slug>.md`)

```markdown
# <Title>

- **Status:** Draft | Approved
- **Stack profile:** python-fastapi | ts-nextjs-react | streamlit | fullstack
- **Owner:** <owner_handle>

## 1. Problem & Goal
<2–4 sentences: what problem is being solved, for whom, and what "done" looks like.>

## 2. Non-Goals
- <Explicitly out of scope for this iteration>

## 3. Architecture & Module Boundaries
- **Modules / files touched:** `<paths>`
- **Interfaces / API contracts:** <endpoints, schemas, Pydantic/TS types>
- **Data / migration impact:** <none | additive migration | destructive (human-gated)>

## 4. Verification Plan
- **Unit:** <pytest / vitest targets>
- **Integration:** <FastAPI TestClient / AppTest / API route tests>
- **E2E / Visual:** <Playwright routes if UI changes>
- **Merge gate commands:** `<verify_commands>`

## 5. Risks & Human Gates
- <auth / money / destructive schema / infra_ci / external APIs>

## 6. Tracer-Bullet Ticket Breakdown
1. <Slice 1 — foundation / contract> (Blocked by: none)
2. <Slice 2 — core behavior> (Blocked by: #1)
3. <Slice 3 — UI / integration / hardening> (Blocked by: #2)
```
