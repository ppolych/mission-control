# Commands: reports

## Contents

- [Operational reports](#operational-reports)
- [Evidence and diagnosis reports](#evidence-and-diagnosis-reports)
- [Continuation hints and installation identity](#continuation-hints-and-installation-identity)
- [Next action](#next-action)
- [Structural traceability in evidence-audit](#structural-traceability-in-evidence-audit)
- [Compact reports and structural indexing](#compact-reports-and-structural-indexing)
- [Report behavior](#report-behavior)

Read-only commands and how to interpret them.

## Operational reports

`metrics --mission PATH` emits one JSON line derived from validated checkpoint and
journal. It does not write metrics.jsonl automatically. Use its exit_id to deduplicate
explicit exports, and export after final goal review. Unknown usage/interventions
are null; schema-2 journal counts are unavailable rather than invented.

`handoff --mission PATH` returns structured current goal, status, approval and
evidence pointers without changing state. It is historical context, not authority
to execute or proof that approvals/evidence remain current.

`lessons-search --lessons-root PATH --query TEXT [--limit 10] [--offset 0]`
works without initialization. It searches a known bounded Markdown store, skips
symlinks and unsupported files, and returns path/line references plus next_offset.
Files it could not read, such as those over 64 KiB, appear in `skipped_files` and set `truncated`.
Repeat --query for AND matching per line. Unknown/missing store or invalid bounds
return 2. Read the detailed semantics (`references/continuation-and-observability.md`) before
using exports or interpreting an incomplete scan as an absence of lessons.

The guidance for progress classification, safe bounded polling and retries does
not add an implicit execution retry or alter inspect/approval/budget rules.

## Evidence and diagnosis reports

- `evidence-audit`: read-only schema-3 sufficiency gaps; return 0 means report
  generation. Inspect all_sufficient and criteria.
- `criterion-review ... --evidence-kind KIND` (repeatable): required when an
  acceptance item opts into evidence_kinds. Kinds: existence/content/behavior/
  integration/manual/source. Labels require real inspection; they are not proof.
  `source` needs `--evidence-ref source:https://...` naming where the fact comes from, and
  never accepts a project file; `validate` says so before the contract freezes.
- `diagnose`: recorded-fact failure classes and recovery-first next checks.
- `lesson-audit --record FILE [--as-of ISO]`: advisory validity/age/contradictions.

## Continuation hints and installation identity

`handoff` and `diagnose` now add `installation` (version, absolute CLI path and fresh engine fingerprint) and `mission_directory`. Each step adds `missing_assessments`, `unverified_assessments`, `blocked_dependencies`, `suggested_action` and `retry_authorized: false`. Assessment indices are zero-based check positions. These read-only reports spend no attempts, append no journal events and do not detect the host UI's agent/plan mode.

Suggested actions prioritize user denial, mission stops, uncertain-outcome recovery and pending approval. Active steps suggest completing assessments or verification; pending work reports dependencies, other active work, revalidation and budget boundaries. All suggestions require current evidence and independent lifecycle/host permission checks; they never authorize retry or automatically resume a stopped mission.

Prefix resolution is reused only within one allowed-path validation call. Each later validation resolves again. Approval/evidence checks and postflight cache bindings remain fresh.

## Next action

`status`, `handoff`, `handoff --compact` and `diagnose` report `next_action`, derived from the checkpoint and relevant current observations. Successful transitions print the same command as `next (advisory): ...` on stderr, as does `start` when it refuses or waits; stdout is unchanged.

In a continuous session use the latest transition result and hint. After an
interruption or a missing hint, inspect `handoff --compact` for the pinned
mission. Inspect `status` for the history of findings, `coverage --compact` for stale evidence
and `recovery` for uncertain work. A compact handoff gives only the count
of pending approvals. Retrieve the full request before asking for a decision.
Repeat `start` with the original mode, including `--revalidate` when applicable,
to refresh an outstanding request against the current watched inputs.

| Field | Meaning |
| --- | --- |
| `action` | `start`, `revalidate`, `assess`, `verify`, `inspect_recovery`, `inspect_approval`, `inspect_validation`, `wait_for_user_decision`, `criterion_review`, `finish`, `goal_review`, `report_outcome`, `inspect_stop_reason` or `ask_user`. In strict missions also `red`, `prove`, `test_first_note`, `already_satisfied` and `scope_note`; with a panel `acceptance_panel`; for reviews `fix_unmet` and `obtain_evidence`; and `resume`, `controller_adopt` or `continue_revision` when the mission itself needs it |
| `step` | Step concerned, or null |
| `argv` | Arguments after `mission.py`, empty when no command applies. Uppercase words are placeholders |
| `note` | What to do before running it |
| `requires_user` | True when only the user can decide what happens next |
| `advisory`, `retry_authorized` | Always true and false: the hint grants nothing |

After a step is verified, the hint names the criteria that are ready for review before the next `start`:
the first in `argv`, up to eight more in `note`. A criterion is ready when every step it maps to is
completed, their receipts are current and nobody has reviewed it. Inspect the evidence of each one first. The reviews and the command
named after them can then share one shell call joined with `&&`, which stops at a refusal or an `unmet`
verdict. A review is a judgment, so never join it to the `verify` it depends on.

Steps are taken in contract order, so a waiting approval can be named while an independent step is also ready. A `finish` hint does not prove coverage is current: `finish` checks that itself.
When current coverage cannot be read, continuation advice calls for inspection.
Handoff derives its advice and summary from one coverage report. Each report
checks a mapped receipt once, even when several criteria depend on the step.
Subsequent commands and lifecycle gates observe the evidence afresh.

## Structural traceability in evidence-audit

The read-only schema-3 `evidence-audit` report includes `traceability.criteria`.
Each item contains the acceptance `id`, its contributing `steps` (each with `id`,
`checks` containing zero-based `index` and `kind`, and declared `outputs`) and
`relationship: declared_step_mapping`. Command arguments and output content are
not added to this structural report.

`traceability.unmapped_steps` lists support work without acceptance_refs. It is
informational and does not reject valid contracts. `traceability.behavior_proven`
is always false: this section describes declarations, not execution or semantic
coverage. The existing coverage/sufficiency fields remain separate and unchanged.
A step mapped to several criteria exposes the same shared checks for each;
reviewers must assess which checks actually establish each outcome.

Inspect this map before execution alongside the drafted scenarios. Use the
execution-context workflow (`references/execution-context.md`) for a selected mission's brief,
decision log and combined-outcome review. No new command, schema field, authority,
attempt consumption or lifecycle transition is introduced.

## Compact reports and structural indexing

`handoff --compact` is an optional read-only projection. It includes installation
identity, goal, constraints, selected root/workspace/contract, stop reason, active step, status counts,
at most five step rows, next_ready_step, omitted_steps and pending_approval_count.
Completed steps appear only in `step_counts` and `omitted_steps`, unless one still
needs revalidation, recovery or a decision. For a panel with `lifecycle`,
`completion_summary.acceptance_panel` gives the current `evidence_digest` and at
most five `open_findings`, with `omitted_findings` counting the rest.
A ready identifier is advisory, not an approval or retry grant. Use plain handoff
for the complete report.

`coverage --compact` counts every criterion by state and gives detail for at most ten
that still need a review, with the start of its description and the earlier verdict. It also
lists every stale step and every invalid exact receipt. `omitted_open_criteria` counts
the open rows left out. Whole texts, quotes, signatures and file hashes are only in plain `coverage`.
`--compact` on any other subcommand is rejected before checkpoint mutation.

Active-work status is collected once per report. Acceptance-to-step indexes are
local to each call and shared by coverage/traceability in evidence-audit. They
store structural relationships only, not file hashes or mutable authorization.
Existing fresh observations and receipt checks remain unchanged.

## Commit gate

`gate [--commit SHA [--remote-sha SHA]]` is read-only and compares a commit with the recorded evidence. It exits 0, 1 or 2, and is
not a sandbox. Its tables are in `references/strict-gate-and-proof.md`.

## Report behavior

Reports (`status`, `history`, `metrics`, `handoff`, `coverage`, `recovery`, `diagnose`,
`evidence-audit`, `revision-diff`) read the atomically replaced checkpoint without taking
the mission lock, and refuse a non-regular `.lock` entry. Other commands report a busy lock
by name with exit 2. Only `init` creates a mission directory. `status`, `handoff` and
`diagnose` include `goal_review_status`: `missing`, `pass`, `fail` or `not_applicable`.
`resume` accepts `--rationale`, required from `human_abort`, recorded in `resume_history`.
