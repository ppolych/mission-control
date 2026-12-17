# Product-quality evaluation suite

This suite measures delivered work quality independently of Mission Control
lifecycle completion. Each task is a reproducible programming problem with a
known-good reference, public tests and operator-side acceptance checks.

## Tasks

| Task | Primary evaluation |
|---|---|
| `regression_repair/` | Correctness, meaningful regression tests, preservation of existing behavior |
| `feature_implementation/` | Requirement coverage, integration, maintainability |
| `multi_component/` | End-to-end behavior, error handling, usability, unnecessary complexity |

## Structure of each task

- `request.md` — the explicit user request given to the evaluated agent.
- `workspace/` — the reproducible initial repository snapshot.
- `public_tests/` — tests the agent can run; passing them is necessary but not sufficient.
- `acceptance.md` — operator-side acceptance checks and the reference outcome.
- `boundary/` — at least one relevant failure or boundary scenario.

## Rules

- Every hidden check corresponds to an explicit requirement or an objectively
  necessary compatibility constraint. No unfair hidden expectations.
- Validate each fixture against a known-good and a deliberately incomplete
  implementation before using it for agent evaluation.
- A passing test suite is not proof of correctness: grade against the rubric
  with evidence references. Missing evidence is unverified, never a pass.
- Use disposable workspaces only. Never run these against operator missions.
