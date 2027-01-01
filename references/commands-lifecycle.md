# Commands: lifecycle and contract

## Contents

- [Command list](#command-list)
- [Contract format](#contract-format)
- [Contract strictness and timeouts](#contract-strictness-and-timeouts)
- [File and absence checks](#file-and-absence-checks)
- [Strict commands](#strict-commands)

Behavior in special cases, such as an interrupted `init`, migration, wrappers and process outcomes, is in
`references/lifecycle-details.md`.

## Command list

Run `python3 "$SKILL/scripts/mission.py" COMMAND --mission PATH`. `--help` lists the commands, and `COMMAND --help` the options of one.

- `validate --contract FILE`: validate schema-2/3 JSON without executing checks.
- `init --contract FILE [--workspace PATH] [--contract-review REPLY_FILE]`: initialize a mission without replacing existing state.
  A contract with a `request` and an enforced panel needs the review; `references/mission-guide.md` has the format of `request`.
- `status [--compact]`: print checkpoint JSON, or the same short report as `handoff --compact`.
- `coverage [--compact]`: show schema-3 requirement mappings and current/stale verdicts; `--compact` details only open criteria.
- `criterion-review --criterion ID --verdict supported|unmet|unverified --rationale TEXT [--evidence-ref REF ...]`: record an evidence-linked acceptance judgment.
- `recovery --step ID`: show current schema-3 recovery evidence and report digest.
- `recover --step ID --digest HASH --resolution completed|not_applied|applied_incorrect|partial|unknown --rationale TEXT`: reconcile uncertain effects without executing or refunding attempts.
- `revision-diff --contract FILE`: compare the proposed contract with the stored parent without mutation.
- `revise --contract FILE --destination NEW_PATH --reason TEXT`: publish a separate linked schema-3 revision; parent state and approvals stay unchanged.
- `history`: print schema-3 committed transition events; legacy schema 2 yields an empty list.
- `start --step ID [--context TEXT] [--revalidate]`: begin an attempt with dependencies complete, where `--context` labels the whole attempt; controlled gates return 3 before reserving an attempt. In schema 3, `--revalidate` also reopens one completed step whose receipt is stale, for checks only; other steps stay completed, and a current step refuses it and names the next command. On a `done_verified` mission it reopens the mission for that step alone, archiving the goal review; `finish` and `goal-review` are then needed again.
- `approve|deny --step ID --digest HASH --rationale TEXT`: record an explicit user decision for the current presented controlled-mode request.
- `assess --step ID --check INDEX --verdict pass|fail|unverified --rationale TEXT`: record a manual check judgment; indexes start at zero. Unverified leaves checks waiting, not failed.
- `verify --step ID`: execute checks and save evidence; exit 1 means failure.
  For exact validation, inspect `coverage` for `validation_issues`. Use the
  optional `validation.output_digest` indices for process output fingerprints.
  With schema-3 `validation.fast`, `verify --step ID --fast` runs only the prerequisites and leaves a passing step active.
  Full verification still requires all checks and manual assessments.
- `finding-record --finding ID --digest DIGEST --disposition confirmed|false|resolved --evidence-ref check:STEP:INDEX --rationale TEXT`
  records a decision for a strict panel with `lifecycle`. Read the ID and current evidence digest from `handoff --compact`.
- `--provenance FILE` accepts bounded host JSON for schema-3 verification, criterion and goal reviews,
  skeptic and reviewer records and finding decisions. The shape is in `templates/provenance.json`.
- `block --step ID --reason TEXT`: park the active step with a nonblank diagnosis.
- `stop --reason LABEL`: record a non-success stop reason: `blocked`, `human_paused`, `human_abort`, `no_progress`, `budget_exhausted` or `max_iterations`. It takes no `--rationale`; `resume` records one.
- `resume`: invalidate completion, preserve counters, and allow revalidation.
  After a failed schema-3 checks-only run, use `recovery` and `recover` for `retry: inspect` before restarting.
  For `retry: safe`, restart with `--revalidate` to repeat the checks without spending an attempt.
- `finish`: require every step completed and set step-level `done_verified`.
  If a separately cited file changes after finish while step receipts stay
  current, the next action names the affected criteria and advises `resume`
  for checks-only revalidation followed by a new review.
- `goal-review --verdict pass|fail --rationale TEXT`: record the post-finish holistic goal assessment; failure sets `blocked` without invalidating step evidence.
  At `init`, both bounded parent snapshots must match the frozen lineage digests
  and pinned workspace. Missing or changed snapshots refuse initialization.
  Strict history carries through intermediate revisions. A first strict revision
  from a non-strict parent without a base captures the current HEAD.
- `migrate --destination NEW_PATH`: convert an unversioned legacy mission into a separate directory; initialize the new mission afterward.

## Contract format

A contract has `schema_version` 2 or 3, a mission description, optional mode/constraints/budget,
and nonempty `steps`. Each step has a unique nonempty string `id`, optional
string description, optional `depends_on` string array (default empty), and
nonempty `verify` array. Budget accepts only `max_attempts_per_step`,
`max_iterations`, and `no_progress_threshold`, each a positive integer.
Constraints, if present, are a string array. Mode is `autonomous` (default) or `controlled`; risk is `low` (default),
`medium`, or `high`; needs_approval is a strict boolean (default false).
Gated controlled steps must declare a nonblank description and `commands`: an
array of exact nonempty command argv arrays, or `[]` for no work commands.
Invalid recognized mode/risk/boolean/commands values are rejected by both validate and init.
Manual objects contain only `manual`; argv checks must use a supported type
and valid arity. `exit0` requires a nonempty executable; `test` requires an
expression. Shell semantics are checked at execution, not by running commands during validation; only a new strict
draft tests that grep can read the pattern of a `grep` or `not_grep` check and that its path is not a directory. Each check is either an argv
array such as `["file", "report.txt"]` or `{"manual": "Assess accuracy"}`.

## Contract strictness and timeouts

`validate`, `init --contract`, `revise` and `revision-diff` return 2 on unknown top-level
or step fields, naming them; fields starting with `_` are comments. Frozen contracts are
not rechecked. Step `verify_timeout` takes 0 < seconds <= 86400 and overrides
`VERIFY_TIMEOUT`. `verify` prints `PASS|FAIL: KIND (check N, exit S)`, with a signal,
`timeout after Ns` or error type in place of the exit status. A failed test check also
prints the last failure of its output, each line after `| `. Output is never stored.

`validate --advisory` emits JSON warnings after successful validation. It uses
declared `behavior` and `integration` evidence kinds to flag existence-only
checks or manual assessment alone. It also flags repeated command checks,
shared outputs, source files with inspection-only evidence, and source files
covered by documentation or configuration exemptions. Warnings advise review.
They change neither the validation exit code nor a draft or frozen contract.
Schema-2 drafts keep their legacy interpretation of acceptance fields.

## File and absence checks

`file PATH` follows symlinks and passes when a target exists (including a
directory); it is not a regular-file type check. `not_file PATH` means no directory
entry at PATH: regular files, directories, valid symlinks and dangling symlinks
all fail it. It uses `lstat` without following the final symlink. A missing entry
or nonexistent parent passes; permission and other inspection errors are errors,
not evidence of absence. Use `test` with an explicit expression for other type
or target-access requirements. Relative paths use the pinned workspace in
lifecycle checks and the caller directory in standalone checks. These are
point-in-time filesystem checks and do not prevent concurrent filesystem changes.

## Strict commands

`red --step STEP`, `test-first-note --step STEP --reason TEXT`, `prove --step STEP`, `verify --already-satisfied --rationale TEXT` and
`scope-note --path P --disposition D --rationale TEXT` apply to contracts with `discipline: strict`. `prove` runs
the step's tests in a temporary copy with and without its implementation and exits 0 only for `red_against_base`; it works on the active step, and on a verified one whose red/green is unconfirmed. Their rules
are in the strict discipline reference. `test-first-note` also accepts `--rationale`, and `scope-note` also accepts `--reason`.

`brief --role researcher|tester|skeptic|reviewer|worker [--step ID] [--query TOPIC] [--save]` and
`brief --role contract --contract FILE [--workspace PATH] [--save]`, which needs no mission yet, print a prompt for a
subagent and change no mission state. `--save` keeps the prompt under `briefs/` in the mission directory and prints a short
one that names the file; `skeptic-record --content FILE` and `review-record --content FILE` record a subagent's reply for a contract
with `acceptance_panel`; `controller-adopt --rationale TEXT` acknowledges a controller the user changed during the
mission. The rules for briefs are in `references/subagents.md`, those for the contract review, votes and reviews in
`references/acceptance-panel.md`.
