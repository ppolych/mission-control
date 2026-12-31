# Lifecycle details

## Contents

- [Checkpoint and wrappers](#checkpoint-and-wrappers)
- [Start validation, assessments, and workspace](#start-validation-assessments-and-workspace)
- [Initialization without overwrite](#initialization-without-overwrite)
- [Process outcome evidence](#process-outcome-evidence)
- [Input and recovery validation](#input-and-recovery-validation)
- [Contract selection and retained judgments](#contract-selection-and-retained-judgments)
- [Drafting, final goal review, and learning records](#drafting-final-goal-review-and-learning-records)

Read this for a special case that a refusal or report names. The commands and the contract format are in
`references/commands-lifecycle.md`.

## Checkpoint and wrappers

The checkpoint `state/progress.json` contains status, attempts, evidence,
manual judgments, failure counts, timestamps and stop reason. A contract hash
prevents accidental requirement changes. A nonblocking Unix lock serializes mutating
CLI operations; reports read without it. Checkpoints use same-directory atomic replacement. JSON is the
canonical evidence record; `status` supplies the readable summary.

Shell wrappers retain `file`, `not_file`, `exit0`, `exec`, `test`, `grep` and `not_grep`. `not_grep PATTERN PATH` passes
when the pattern is absent; a missing file is an error.
In the standalone wrapper, separate checks with `--`. To pass literal `--`
arguments, use `verify.sh --single TYPE ARGS...`: every token after `--single`
belongs to one exact check, with no separator parsing. For example:
`verify.sh --single exit0 printf '%s\n' -- hello`. Single mode cannot chain
checks; invoke the wrapper separately or use contract checks for multiple arrays.
JSON contract checks always preserve each array exactly, including literal `--`;
they never use the wrapper's separator parser. `exec` accepts one trusted Bash string and enables
pipefail. `VERIFY_TIMEOUT` defaults to 60 seconds. Exit codes: 0 success,
1 negative check/repeat, 2 invalid input or execution error. Standalone wrapper commands execute in the caller's current directory.
Lifecycle checks execute in the mission's pinned workspace. Paths containing spaces remain single arguments.

Legacy repeat commands: `record TOOL ARGS...`, `check TOOL ARGS...`, `history`,
`reset`. `NO_PROGRESS_STATE` selects the JSON history file and
`NO_PROGRESS_THRESHOLD` defaults to 2. Parallel records wait briefly on a lock next to the history file, so none are lost. History contains hashes rather than
arguments; legacy text histories must be reset or replaced. These compatibility
commands count calls, not failures; the lifecycle CLI tracks verification failures
per step and context.

Migration supports legacy `features`/`steps` and `steps`/`verify`. It preserves
original JSON in `legacy/`, retains legacy completion as historical metadata,
and converts textual checks to manual criteria. Review these before initializing;
no legacy text is automatically executed. Migration does not copy external artifacts.

## Start validation, assessments, and workspace

Start checks status, single-active-step and dependencies before budget limits.
An invalid transition returns 2 without writing the checkpoint or stopping an
active mission. A valid start exceeding the whole-mission iteration cap records `max_iterations`.
A denied per-step retry marks that step `budget_exhausted: true`, returns 1, and
records mission-wide `budget_exhausted` only if no useful ready work remains.

Missing manual assessments are incomplete input, not a failed criterion. Verify
preflights their presence before running any deterministic commands, returns 2,
and leaves state unchanged. Assess the still-active attempt, then verify again;
no attempt is refunded or added. An explicit `fail` verdict is a real failure:
verification runs deterministic-first, records the failure and ends the attempt.

Initialization pins an absolute, resolved workspace: `--workspace PATH`, defaulting
to the initialization caller's current directory. All lifecycle file checks and
subprocesses use that directory; evidence records it. Later caller directories
cannot change verification semantics. There are no per-check directory overrides.
A missing workspace returns 2 without changing state. Commands may themselves
change directories, and absolute check paths remain absolute.

Older checkpoints without a workspace must use `resume --workspace PATH` once;
this invalidates completion and pins the selected directory without resetting
budgets. An already pinned workspace cannot be overridden. Inspect legacy evidence
to select the correct workspace before resuming. Standalone `verify.sh` remains
caller-relative because it does not load a mission.

## Initialization without overwrite

If `contract.json` already exists, init compares parsed JSON with the supplied
contract. Different content is an error; neither contract nor existing checkpoint
is modified. Identical content is accepted without rewriting its original bytes,
including `init` reading the destination itself (or omitting `--contract`).
Destination contract symlinks are rejected rather than replaced. Invalid existing
JSON is an error, not permission to overwrite it.

Contract and checkpoint writes are individually atomic, not one transaction.
An interruption after contract creation can leave a contract-only mission. Retry
init with the same contract and the intended workspace; init writes only the
missing checkpoint. Workspace is pinned when that checkpoint is created. Any
existing checkpoint, including an unreadable one, prevents initialization from
resetting state; inspect or recover it explicitly.

## Process outcome evidence

`code` is the normalized check result: 0 pass, 1 negative result, 2 execution
error. It is separate from `command_exit_status`: the actual subprocess return
code (for example 2 for `exec "exit 2"`). A process killed directly by a signal
has a negative return code, a positive `signal` number and `error_type: signal`.
Shell-translated signal statuses, such as 143, remain ordinary positive statuses;
the controller does not infer an underlying signal from them.

A timeout records code 2, `error_type: timeout`, and null exit status/signal
because no normal return status was obtained. Start/inspection errors record
code 2 and only their exception class (for example `FileNotFoundError`), with
null exit status/signal. No exception message or subprocess output is retained.
Manual and filesystem checks have null process status and signal. A grep syntax
or I/O error retains its process status with `error_type: grep_error`. Malformed
`test` expressions likewise retain status 2 with code 2 and `error_type: test_error`;
a valid false expression remains code 1.
Lifecycle `verify` returns 1 for any recorded unsuccessful check, while wrapper
execution errors return 2. Input/preflight errors return 2 without consuming an
additional attempt. Check definitions and manual rationale remain verbatim;
these fields must not contain secrets.

## Input and recovery validation

Command argv strings cannot contain NUL bytes. The `file`, `not_file`, `grep` and `not_grep`
filesystem path arguments cannot be empty; an empty string is never shorthand
for the workspace directory. Assessments require nonblank
rationale. Checkpoint structure, step identifiers/statuses, counters, mappings,
stored evidence, history and observation records, and the single-active-step invariant are validated before every command;
malformed state returns an input error without repairing or resetting it.
Preserve the file and inspect it before explicit recovery. Pending controlled requests validate the complete stored step, request status,
workspace, revalidation boolean and matching digest; malformed requests are
rejected without being silently regenerated. Structural validation
is not evidence authenticity or protection against deliberate state edits.

Migration parses legacy inputs and backup JSON before writing the destination.
Malformed inputs leave no new destination; ambiguous simultaneous legacy step
collections are rejected. Migration writes the complete contract and backups into
a reserved sibling staging directory, then publishes them with a directory rename.
A write or publication failure leaves the destination absent and cleans up staging
on normal exception handling, allowing retry. After an abrupt exit, rerun the same
migration with the same destination: a destination-specific lock permits safe
removal and rebuilding of stale staging. A still-running migration causes an
input error without touching its staging. Source files are never modified.

The reserved sibling paths are `.mission-migration-<destination-hash>.stage` and
`.mission-migration-<destination-hash>.lock`. Do not store user files there. The
lock file intentionally persists to preserve the shared lock inode; it is not a
failed migration. Symlink or nondirectory staging entries are refused. Unrelated
directories, including random staging left by older versions, are not removed.
A crash still stops the process; recovery occurs on the next invocation. This is
a cooperative local workflow, not a guarantee against hardware failure, filesystem
corruption, or arbitrary concurrent external filesystem edits.

## Contract selection and retained judgments

`--contract` is accepted by `init`, `validate`, `revision-diff` and `revise`.
Revision commands load the stored parent first and use the supplied file only
as a proposal. Execution lifecycle commands
load the destination mission contract and compare it to the checkpoint hash;
an external contract cannot bypass a changed stored contract. Contract dependency
validation uses an iterative traversal, including for long chains.

Starting another attempt archives existing manual judgments and evidence, then
clears both. A retry requires fresh assessments, while prior rationale
remains available in history. Legacy migration requires each step's criteria to
be a nonempty array of nonblank strings; bare strings and simultaneous `steps`
and `verify` criteria are rejected rather than guessed or split into characters.

JSON input files are decoded as UTF-8 with optional BOM, independent of process
locale. Both CRLF and LF are accepted. Generated JSON uses UTF-8 without BOM and
LF newlines. This applies to contracts, checkpoints, migration backups and repeat
history. UTF-16 inputs require conversion before use.

## Drafting, final goal review, and learning records

Use `templates/draft-contract.md` to self-answer the five drafting questions.
There is no `plan` subcommand: the structured template is the lightweight planning
interface. Inspect workspace and relevant past lessons first; present a complete
draft rather than asking the user to construct it. Existing authorization governs
execution, not the number of steps. See agent workflow (`references/agentic-workflow.md`).

`goal-review` is an additive command available only after successful `finish`
with all steps completed. It requires an explicit pass/fail verdict and nonblank
rationale, and stores `goal_review` with verdict, rationale, timestamp, goal and
contract hash. Return codes: 0 pass, 1 unmet/uncertain goal, 2 invalid transition
or missing input. It does not run commands, increment attempts, or change step
evidence. The rationale should cite actual artifact/check results and compare
them with the original user request, not just assert that the steps passed.

A fail changes the stop reason to `blocked`. Neither finish nor a later review
can override that stop: use the existing recovery/revision policy. A repeated
review while still `done_verified` archives the previous review, allowing a later
inspection to discover a gap. `resume` archives and removes the current review
and invalidates completion normally. Goal review cannot override `human_abort`,
`human_paused`, budget exhaustion or other stopped states.

Compatibility: existing contracts need no migration and `finish` retains its
step-level behavior. The agent-facing skill requires the post-finish review
before reporting success; old CLI callers are not forced into a new workflow.
This is a recorded human/agent assessment, not automatic semantic verification.
Contract-time holistic criteria or an ordinary final `goal-check` step supplement
it using existing `assess` and `verify` commands.

The agent, not the CLI, writes `.mission/lessons.md` (at most two lessons per
mission), the non-done retro in `.mission/decision-log.md`, and explicit exports from `metrics`
in `.mission/metrics.jsonl` (requested by this skill workflow). Templates supply
formats; these artifacts never mutate the frozen contract or reset budgets.
Metrics use actual final exit labels and cumulative execution attempts; human
interventions are null when unknown. Exit IDs prevent duplicate snapshots.
Resumed exits are one mission for five-mission learning reviews. Skill-level
promotions and version policy are in skill learnings (`references/skill-learnings.md`).
