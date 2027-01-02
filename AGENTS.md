# Repository Guidelines

## Validation evidence

Keep schema-3 `validation` and panel `lifecycle` opt-in. Recheck bindings around
each check and before relying on full receipts. Only current fast file checks
may be reused. Named tests need individual results. An enforced blocking finding
survives a clean review until a current disposition. Host provenance is a claim.
See [validation evidence](references/validation-evidence.md) and the regression
tests for validation identity, census, finding lifecycle, fast checks and provenance.

## Working Rules

These rules are the author's and apply to every agent working in this repository.

- Commit only as `Panos Polychronis <ppolych@netcompany.com>`, for both author and committer. Add no `Co-Authored-By` or other attribution trailers: `git -c user.name='Panos Polychronis' -c user.email=ppolych@netcompany.com commit`.
- Work directly on `main`, with no feature branches. Commit only after `evals/check_all.sh` passes.
- Write everything in the project in English: code, comments, docs, tests and commit messages.
- No god files: every tracked text file stays at or below 400 lines, with one responsibility per module.
- There is no hosted CI, and none should be added.

## What This Is

Mission Control is an agent skill written for the Nestor host. It orchestrates multi-step goals with durable state and evidence-based verification. `SKILL.md` holds the instructions agents follow, and `scripts/mission.py` is the controller CLI they call. It records and checks work: it does not execute declared work commands or sandbox anything.

## Architecture

- **Entry point:** `scripts/mission.py` adds its own directory to `sys.path` and calls `mission_control.cli.main`. It maps every uncaught error to exit 2, because exit 1 means a controller refusal. `cli.py` dispatches commands, `cli_parser.py` defines the flags, `cli_help.py` says which command reads which flag and `cli_aux.py` runs commands that need no checkpoint. `verify.sh` and `no_progress.sh` are thin wrappers for the `checks` and `repeat` subcommands.
- **Install unit:** `scripts/` plus root `VERSION`. `settings.py` reads `VERSION` from two directories above the package, so moving either one breaks startup. The cache engine fingerprint hashes the entrypoint and every package source file, so any code change invalidates cached analyses.
- **Lifecycle:** `validate → init → start → (work) → assess → verify → criterion-review → finish → goal-review`. `init` freezes the contract and pins the workspace. Requirement changes go through `revision-diff` and `revise` into a separate directory, never by editing the frozen contract.
- **Runtime state:** everything lives in the consuming workspace's `.mission/`, never in this repo. The checkpoint is `.mission/state/progress.json`; for schema 3 it also embeds the hash-chained transition journal, so both commit atomically.
- **Contract schemas:** 2 and 3 coexist and are versioned separately from the release. Schema 2 behavior must keep working, with no automatic upgrade. Schema 3 adds acceptance mapping, verification receipts, recovery reports, watches, effects and `allowed_paths`.
- **Exit codes** are part of the agent contract: 0 success; 1 refusal, check failure or exhausted work; 2 invalid input or transition; 3 waiting for a controlled-step decision. CLI syntax and checkpoint formats must stay stable.

Where the code lives in `scripts/mission_control/`:

| Concern | Modules |
| --- | --- |
| Contract parsing and validation | `contract.py`, `validation.py`, `contract_index.py`, `revisions.py` |
| Lifecycle transitions and rules | `transitions.py`, `lifecycle_start.py`, `lifecycle_verify.py`, `lifecycle_stop.py`, `lifecycle_rules.py` |
| Module loading on slow drives | `loader.py` (never a source of the controller fingerprint) |
| Persistence and locks | `fsio.py`, `storage.py`, `publication.py`, `journal.py`, `store.py` |
| Controlled mode, recovery, budgets | `approvals.py`, `recovery.py`, `budgets.py` |
| Running checks, file evidence | `checks.py`, `validation_tier.py`, `processes.py`, `observations.py`, `coverage.py` |
| Independent review, controller identity | `panel.py`, `panel_rounds.py`, `brief.py`, `brief_file.py`, `request_text.py`, `request_parts.py`, `controller_identity.py` |
| Proof against the mission base | `base_proof.py`, `base_copy.py` |
| Read-only reports | `reports.py`, `compact_handoff.py`, `guidance.py`, `next_action.py`, `quality.py`, `traceability.py` |
| Advisory helpers | `lessons.py`, `ranking.py`, `impact.py`, `services.py`, `cache.py` |

## Enforced Constraints

- **Performance:** measure with `evals/benchmark.py` before optimizing, also with `--install-root` on the kind of drive the skill is installed on, and change only what measurably matters. Keep imports inside the branch that needs them (`tests/test_performance.py`). Never weaken journal validation or freshness checks for speed.
- **File size:** see Working Rules; `tests/test_platform.py` enforces it. In `scripts/`, lines also stay within 160 characters and functions within 120 lines (`tests/test_review_fixes.py`).
- **Docs move with behavior:** update `README.md`, `references/commands-*.md` and `templates/` alongside CLI changes. Keep `SKILL.md` under 10,800 bytes and put workflow detail in `references/`, mainly `references/mission-guide.md` (drafting) and `references/running-missions.md` (after `init`). Record test results in `references/operational-validation.md`, not in new historical counts elsewhere.
- **Read-only commands:** reports and invalid requests must not append journal events or change checkpoint bytes. Reports take no lock but refuse a non-regular `.lock` entry.
- **Locks:** regular persistent inodes opened no-follow. Never unlink or truncate them.
- **Tests:** use temporary missions and never run failure paths against real operator state. New tests patch the owning module directly; `tests/core_adapter.py` exists only for legacy fault-injection tests, and `tests/v3_fixture.py` provides the schema-3 fixture.

## Project Structure & Module Organization

Mission Control 0.4.3.1 is a Nestor orchestration skill with a Python core and Bash entrypoints.

- `VERSION` is the canonical release; keep skill metadata consistent. Contract schemas 2 and 3 are separate from the release version.
- `SKILL.md` is the concise agent entrypoint; workflow details belong in `references/`.
- `scripts/mission.py` is the CLI entrypoint; `scripts/mission_control/` handles lifecycle, verification,
  migration, goal review, and digest-bound controlled-mode approvals.
- `templates/` supplies contracts, five drafting questions, decision logs, lessons, and metrics entries.
- `references/skill-learnings.md` records evidence-based skill improvements.
- `tests/test_mission.py` preserves lifecycle compatibility; `tests/test_controlled.py`
  covers risk-aware approval, denial, strict validation, and resume behavior.
  `tests/test_controlled_review.py` covers transition, workspace identity, and
  pending-snapshot regressions from the five-pass review.
- `tests/test_v03.py` exercises schema-3 acceptance, effects, watch digests,
  recovery, revisions and transactional journal behavior in temporary missions.
- `tests/test_v03_review.py` covers the second five-pass review: verification
  receipts, recovery replay, ungated workspace identity, lock files and approval
  drift during checks, including compatibility with pre-receipt checkpoints.
- `references/evidence-recovery.md` owns the detailed schema-3 workflow.
- `tests/test_agentic_tools.py` covers read-only metrics/handoff exports, selective
  lesson retrieval, legacy state, malformed journals and the corrected metrics template.
- `references/continuation-and-observability.md` and `references/review-quality.md`
  own continuation, bounded polling/retry, export and evidence-based audit rules.

Runtime artifacts belong in the consuming workspace’s `.mission/` directory, outside this skill’s source.

## Build, Test, and Development Commands

Requires Linux (including WSL2) or macOS, Python 3.11+, Bash, standard Unix tools, and Unix locking. No pip dependencies are required.

```bash
evals/check_all.sh
python3 scripts/mission.py --version
python3 evals/run_tests.py
python3 -m unittest discover -s tests -v
python3 evals/run_behavioral.py --baseline evals/baseline-control-plane.json
python3 evals/mutation_check.py
python3 scripts/mission.py validate --contract templates/contract.json
bash -n scripts/verify.sh scripts/no_progress.sh
shellcheck scripts/*.sh
python3 scripts/package_release.py
```

Run everything from the repository root, because tests resolve `scripts/mission.py` relative to the working directory. No formatter or build step exists. A change to the skill needs both the unit suite and the behavioral baseline. The baseline covers CLI conformance only, so do not claim autonomy gains without reviewed real agent runs (`evals/agent_trials/`, `evals/nestor_trials.py`, `evals/agent-scenarios.md`). `evals/agent_trials/trials.py run` starts real sessions on the logged-in account: run it only when the author asks (tests/test_agent_trials.py). Each hidden test needs a sentence in its task's `basis.json`, and reports never call a difference shown when its interval contains zero (tests/test_trial_reports.py).

`evals/run_tests.py` runs the same tests as the serial command, one process per file and up to eight at a time, and fails if any discovered test did not run (tests/test_parallel_runner.py). Tests must therefore not share state outside their own temporary directory.

There is no hosted CI: run `evals/check_all.sh` on each supported platform (it also repeats the suite with a symlinked `TMPDIR`, as macOS has, at the same time on 16 or more processors). Tests must resolve temporary paths before comparing them. Run from the repository root. Focused example: `python3 -m unittest discover -s tests -k GoalReviewLifecycle -v`.

## Coding Style & Documentation

Use snake_case identifiers, quoted shell expansions, and two-space JSON indentation. Match surrounding code; avoid unrelated reformatting. No formatter is configured. Keep instructions, README, templates, and command documentation consistent. Honor LF checkout rules; read JSON as UTF-8 with optional BOM and write UTF-8/LF independently of locale.

## Testing & Workflow Guarantees

Add regressions before fixing bugs or changing CLI behavior. Use temporary workspaces and isolated repeat history. Preserve the existing test suite, single-active-step design, frozen contracts, pinned workspace, exact argv boundaries, and execution budgets. Test migration faults/crash recovery; never unlink persistent locks or clean unrelated staging.

Inspect workspace and relevant lessons before presenting a complete contract draft. Use the self-answered template instead of adding an unnecessary planning CLI. Preserve host authorization. Step count creates no gate. Autonomous keeps existing
behavior; controlled pauses before high-risk or explicitly gated steps. Waiting
spends no attempts, approvals bind to contract/workspace digests, and denials
block the step for that revision without retry. Test independent ready work and
legacy checkpoints. See references/commands-lifecycle.md for lifecycle and return codes.

## Controlled-Mode Regression Rules

- Validate single-active-step and dependency constraints before handling a denied
  retry; rejected transitions must leave the checkpoint bytes unchanged.
- Before approving or starting gated work, recording its manual assessment, or
  verifying it, require the pinned workspace to exist and resolve to its stored
  canonical path. Refusing work remains possible when the workspace is missing.
  This preflight is not a sandbox or protection against filesystem races.
- Both `assess` and `verify` require a current contract/workspace-bound approval
  for gated controlled steps. Host permissions remain independently necessary.
- Validate pending requests completely: step snapshot, request status, absolute
  workspace, strict revalidation boolean, and digest. Reject malformed snapshots
  without silently repairing them or consuming attempts.
- Install/copy the complete `scripts/` directory with `VERSION`; the entrypoint requires its adjacent `mission_control` package. Keep every Python file at most 400 physical lines. Preserve autonomous defaults, exact argv, and legacy recovery.
- Use isolated temporary missions for regressions; never exercise failure paths
  against operator state. Run the full suite plus skill/template validation,
  Bash syntax checks, and ShellCheck. Record actual results in the release notes.

## Schema-3 Invariants

- Preserve schema-2 lifecycle behavior. Never upgrade a frozen contract in place;
  revisions publish a separate directory with parent snapshots and lineage.
- Every acceptance item must map to steps. File existence alone is not behavioral
  proof: record explicit supported/unmet/unverified verdicts with real evidence.
  Finish and passing goal review require current supported schema-3 coverage.
- Supported review requires current verification receipts for mapped declared
  outputs and watched inputs. Do not re-bless changed artifacts with old checks.
  Older schema-3 evidence without receipts requires checks-only revalidation.
- Watched inputs bind controlled approvals; declared output/input evidence changes
  invalidate acceptance reviews. Observations are bounded, no-follow file hashes,
  not backups or a sandbox. Declared effects do not enforce tool permissions.
- Uncertain executions using inspect retry policy require report-bound recovery.
  Completed recovery authorizes checks only; partial/unknown remains blocked.
  No recovery refunds attempts, executes work, or overrides a user denial.
- Recovery reports bind status, revalidation eligibility and reconciliation
  sequence. A prior decision invalidates the old report digest even if file hashes
  did not change; obtain a current report before the next reconciliation.
- Every schema-3 assessment/verification validates the canonical workspace even
  when ungated. Successful verification rechecks workspace and gated approval
  identity before committing completion; checks may already have run on refusal.
- Commit transition events and checkpoint state atomically in one file. Validate
  the hash chain before mutation; readonly commands and invalid requests append
  nothing. This local unkeyed journal is diagnostic, not authenticated evidence.
- Mission and publication locks use regular persistent inodes, no-follow and
  nonblocking opens, with no truncation or unlink. Refuse symlink/FIFO locks and
  preserve lock contention behavior. Test these only with disposable fixtures.

Keep legacy finish behavior compatible. Agents must review the combined outcome after finish; failed goal review blocks success without discarding step evidence. Repeated finish must preserve exit identity.

Retain at most two lessons per mission. Derive metrics with the read-only helper;
retain exports explicitly, deduplicated by exit_id. Unknown tokens and human
interventions stay null. Do not convert recorded approval counts into invented
human interactions. Handoff and lessons are context, not live evidence or authority. Review five distinct missions, not resumed exit snapshots. Promote recurring lessons only with evidence; behavior-changing promotions require tests and a documented release bump.

## Commits, Pull Requests & Security

Use imperative subjects; describe behavior, validation, and limitations. Exclude secrets from recorded definitions and rationale. WSL uses Linux Python and quoted Linux paths; follow `references/wsl.md`. Do not claim untested mounted-drive compatibility.

## Operational Helpers

Version is 0.4.3.1. Every committed change gets the next release number, by explicit author instruction. Keep VERSION, skill metadata
and current documentation consistent. Keep metrics/handoff/search/impact read-only and all helpers dependency-free.
Store publication and service observations may update only explicitly selected
auxiliary files under persistent locks; they grant no lifecycle permissions. Search only
a known bounded lessons scope, with no-follow regular-file reads and source
references. Preserve active jobs on polling timeouts; retries never override
recovery, denials or budgets. Use the review rubric and disposable reproductions.

## Reliability

`tests/test_grok_patterns.py` covers process-group cleanup, cooperative shared-store
CAS, checkpoint/journal limits, optional diversity ranking, advisory circuit
breakers and bounded code-impact candidates. Keep timeout cleanup separate from
recovery judgments: a killed process group does not prove external actions were
not applied. Do not retry side effects via service probes. Check both state read
and write caps before publishing a checkpoint, preserve the old file on refusal,
and never truncate a journal to bypass limits. Treat impact/search results as
source-linked candidates, not proof or resolved symbol bindings.

## Evidence Quality

`tests/test_quality032.py` covers optional evidence-kind requirements, read-only
sufficiency/diagnosis, contradictory/stale lessons, analysis cache scope and raw
payload refusal, invalid input preservation and behavioral report validation.
Run `python3 evals/run_behavioral.py --baseline evals/baseline-control-plane.json`
in addition to the full unittest suite. CLI scenario conformance and actual
operator-reviewed agent runs are separate suites and cannot be compared together.
Do not claim model-autonomy gains without actual runs and review artifacts.

Evidence kinds are opt-in schema-3 requirements with reviewer declarations.
Never change existing frozen contracts or infer behavioral proof from existence.
Diagnoses authorize no retry; cache hits transfer no approvals or verification
receipts. Keep cache/redaction assertions and lesson age judgments explicitly
advisory. Use change-necessity.md to justify refactors/new surface within the
FULL original goal; no scoring-based scope reduction or new approval gate.

## Capacity and Cache Safety

`tests/test_review032.py` covers capacity preflight, cache input drift, strict
lesson timestamps, optimized evaluator execution, and alias-safe output writes.
A known-full journal must refuse verification before running checks. Recheck cache
bindings after reading derived data and before publication; a stale lookup must
not return a report. Dates that are absent/null are unknown; malformed falsey
values are errors. Behavioral invariants must not depend on Python assert, which
-O disables. Evaluation output cannot overwrite its inputs, baseline, assessed
CLI or runner, including aliases; retain old report bytes on write failure and
preserve existing permission bits. Document observation-race limits honestly.

## Python Layout

Keep modules focused on one responsibility and below 400 physical lines, including tests. In `scripts/`, lines stay within 160 characters and functions within 120 lines (`tests/test_review_fixes.py`). CLI syntax and checkpoint formats remain stable. Legacy fault-injection tests use `tests/core_adapter.py`; new tests should patch the owning module directly. Cache engine identity covers the entrypoint and every package source file.

## Declared Artifact Containment

Schema-3 `allowed_paths` is optional; omission preserves legacy behavior and `["."]` permits the workspace. Validate every declared filesystem check path, read/write effect and watch against component-based prefixes; resolve against the caller workspace for validate and the selected pinned workspace before init publication. Reject traversal, absolute paths and symlink escapes/loops without overwriting an existing contract or publishing state. This is declaration policy, not command sandboxing or ongoing monitoring. Keep schema-2, modes, recovery and journal formats unchanged. Regressions live in tests/test_allowed_paths.py.

Containment compatibility regressions live in tests/test_allowed_paths_review.py. Keep workspace-root filesystem checks valid for whole-workspace policies, normalize equivalent root prefixes, and distinguish a non-directory parent from a containment escape. Retain legacy effects/watch validation and all traversal/symlink restrictions.



## Runtime Directory

Use `.mission/` for new mission runtime artifacts, including contract, state, repeat history, lessons, decision log and retained metrics. Use the same explicitly selected mission root for agent-written auxiliary files; configure NO_PROGRESS_STATE accordingly for alternate roots. Never auto-move/merge legacy mission directories. Version follows the author's instruction. Regressions: tests/test_mission_directory.py.

## Agent Guidance and Release Tooling

`handoff` and `diagnose` include advisory continuation hints and fresh installation identity. Missing/unverified assessment indices and blocked dependencies are context, not execution authority. Respect denials, stop reasons, recovery and budgets before any suggested work; never infer host mode or permission from these reports.

Cache publication must reject output/lock aliases of inputs, reports and installed code/version sources. Preserve current evidence and approval rechecks. Allowed-path prefix resolution may be shared only inside one validation call; never reuse filesystem observations across commands or commit boundaries.

Build releases with `python3 scripts/package_release.py`. Keep archive construction in `scripts/release_archive.py`, including deterministic metadata and an embedded SHA-256 manifest. Exclude generated archives, checksums and caches. Packaging must pass extracted-install smoke checks before replacing the release archive.

Test counts and release evidence belong only in [operational validation](references/operational-validation.md); do not duplicate them here. Bump to the next release number with every change, never without one.


## Focused Context and Traceability

Pin one selected mission directory; restore that checkpoint before writing notes
or continuing after interruption. Context refresh alone must not trigger resume.
Use concrete acceptance scenarios and a small optional active-step brief. Record
consequential decisions with evidence, cost if wrong and revisit triggers; notes
grant no approval and cannot amend frozen contracts. Details belong in
references/execution-context.md and the associated templates.

The evidence-audit traceability section reports declared step/check/output links
only, without command arguments or invented per-check requirement ownership.
Shared checks remain shared and support steps are not a new gate. Structural
links never establish behavioral completion; preserve existing receipt freshness,
acceptance reviews and combined-goal review. Tests: tests/test_execution_context.py.


## Reports, Publication and Agent Evaluation

Collect active-work status once per report and share a call-local requirement
index between coverage and traceability. Never memoize file observations,
approvals or receipts across their existing freshness boundaries. Compact handoff
is read-only, limited to five step rows and advisory. `coverage --compact` details at most ten open
criteria and never hides a stale step; `status --compact` is the compact handoff; reject --compact elsewhere.
It omits completed rows unless they still need revalidation, recovery or a decision
(tests/test_compact_rows.py, tests/test_compact_coverage.py).

Release publication uses a regular persistent nonblocking lock, handled-error
rollback and retained recovery files if restoration fails. Never unlink locks.
Crash-atomic ZIP/checksum pairing is not promised; require checksum verification.

Nestor trial preparation and summary live in evals/nestor_trials.py. Preparation
is not an agent run. Use new disposable sessions only; preserve unknown metrics
as null, retain real session/model/evidence and independent operator grades.
Never claim autonomy measurements from fixtures or CLI tests.


## Controller Activation

Skill loading is not controller initialization or active-step proof. For authorized
project mutations, inspect the selected root and restore a valid checkpoint or
validate/init a new contract; require successful start or current matching active
state before project work, then assess/verify actual results. Read-only requests
remain read-only. Bootstrap metadata is a limited exception, not project-write
authority. Preserve counters, frozen contracts, interrupted initialization and
existing permissions; do not add routine approval gates or auto-resume on context
refresh. Details: references/controller-activation.md. No host hook is implied.


## Strict Discipline

`discipline: strict` is an optional schema-3 field; contracts without it keep their behavior and frozen contracts are not upgraded. Details: references/strict-discipline.md and references/strict-gate-and-proof.md. Keep these true: git observation never claims who changed a path, ownership stays unverified, and nothing is ever reverted automatically; `prove` puts files back only in a temporary copy outside the workspace, writes nothing through a link, and a failed control is `inconclusive`, never red (tests/test_base_proof.py). A run without any test is never red (tests/test_ran_nothing.py). A late `prove` on a verified step needs current checks and an unconfirmed label, and changes only that label (tests/test_late_proof.py). An unavailable scope check is reported as not performed, never as passed. An interrupted attempt keeps its strict obligations: its undeclared changes carry over, also into a revision, and checks alone can complete a step that never passed only with a recorded outcome (tests/test_interrupted_attempts.py). Git settings must not change what is seen or certified (tests/test_git_settings.py), and neither may a submodule, a nested repository or a sparse checkout (`repository_paths.py`, tests/test_nested_repositories.py). `gate` stays read-only and only passes content a receipt can prove. Red/green records facts, not test quality, and never asks for work to be undone. A check repeating an external action is refused only on new strict drafts, by exact text, as a heuristic. Regressions: tests/test_discipline.py, test_test_first.py, test_scope_check.py, test_gate.py, test_gate_refs.py, test_external_checks.py, test_small_fix.py, test_gate_push.py. `gate --remote-sha` refuses work older than the mission, except that a first push cannot tell earlier commits apart. Naming the skill requires a mission; that rule is an instruction, not enforcement.

## Usability and Recovery Rules

Regressions live in tests/test_review_fixes.py, tests/test_bug_fixes.py, tests/test_stale_revalidation.py, tests/test_refusal_messages.py, tests/test_draft_in_mission.py, tests/test_post_finish.py and tests/test_draft_checks.py. New strict drafts refuse missing check programs and directory watches; a revision carries its parents' started writes to `gate`. A stale step of a done_verified mission reopens alone, archiving the goal review. Draft contracts live in the mission root; the final advisory names unconfirmed red/green. Refusals name what is missing, so an agent need not read the controller. A completed schema-3 step with a stale receipt may be revalidated alone, for checks only; a failed `init --contract` creates nothing, and `init` refuses declared paths inside the mission directory. Random lifecycle invariants live in tests/test_lifecycle_random.py, whose deep-state test keeps sequences from passing vacuously. `evals/mutation_check.py` breaks safety invariants one at a time and every mutant must be caught; run it after changing safety code. `evals/mutation_hints.json` names the test file to try first and never decides an outcome; refresh it with `--update-hints` (tests/test_mutation_runner.py). Refusals commit only when state changes, and `start` archives previous evidence. `applied_incorrect` depends on `failed_verification`, set by the latest attempt only. Strict field checks run only on new
drafts (validate, init --contract, revise, revision-diff), never on frozen contracts.
Read-only reports take no lock but still refuse a non-regular `.lock` entry. Lock
contention raises `LockBusy`, an OSError. `applied_incorrect` requires a failed
verification and refuses network, external or irreversible effects. Metadata receipts apply
only to declared writes and file evidence refs; watched inputs stay exact-hash because
they bind approvals. `done_verified` keeps its timing for compatibility: expose a
missing review through `goal_review_status` instead of moving the label.

## Advice

Every hint names a command that works at that moment, and following it must never lead back to the same hint without new
information. After a finished mission it names a free directory for the next one. Regressions: tests/test_next_step_advice.py,
tests/test_draft_problems.py, tests/test_way_on.py, tests/test_new_mission.py, tests/test_rechecks_and_revisions.py.

## Report and Review Freshness

A coverage report checks each required step receipt once. Handoff uses the
same report for its advice and summary. All exact receipts of one coverage
report, one stale-step list or one panel digest share one `Observation` of the workspace, tools and commit. Never keep
an `Observation` across commands, reports or check boundaries: `verify` takes a
new one around each check. Recheck evidence on every new command
and at lifecycle boundaries. Resolve executable aliases within one
observation only. Cited files must be present in the review basis. Keep distinct
host observations separate and reject ambiguous Go events. Regressions live in
tests/test_shared_observation.py, tests/test_report_freshness.py, test_provenance.py, test_request_lineage.py and
test_validation_census.py.

## Request Identity and Evidence Diagnostics

New controlled requests bind an ID and revalidation mode. Repeated reads of the
same pending request preserve the digest. A checks-only approval cannot start
new work. Verify both parent snapshots and workspace before revision init.
Handle failed directory sync after publication as uncertain durability. Inspect
published state before retrying. Exact validation reports changed dimensions
or unreadable observations. Optional output digests cover observed combined
bytes, including discarded prefixes. Use the current transition hint during
continuous work and compact handoff after interruption. Regressions live in
tests/test_request_lineage.py, test_observation_boundaries.py and test_prompt_context.py.

## Independent Review and Counted Tests

Details: references/acceptance-panel.md and references/subagents.md. Regressions: tests/test_validation_tier.py, test_acceptance_panel.py, test_controller_identity.py, test_check_kinds.py, test_decided_drafts.py and test_refusal_guidance.py. Keep these true: the argv decides a check's tier and output only refines it, so text a command prints can never promote it; a test runner whose summary cannot be read is `unknown` and never a pass, and a script's exit status 0 does not outweigh failures its summary counts (tests/test_runner_truth.py); the counted-tests rule binds only strict missions whose state records `controller`, so missions initialized by older releases keep their behavior. Panel replies are parsed by the controller, an unreadable reply is inconclusive, an objection counts however it is written and an acceptance with a remark does not (tests/test_panel_replies.py), every record is bound to the content of the declared writes, and `observe` never refuses. The controller cannot prove a reply came from an independent agent: records are claims. The controller fingerprint is a tripwire with a recorded acknowledgment (`controller-adopt`), not protection. Only `git_read.py` and `processes.py` start processes, and every git call uses a listed subcommand, with diffs that run no configured driver and every configured filter driver emptied (tests/test_process_census.py): add a new call site to the census only after review. A check that times out or cannot run is recorded as `environment_failure` and the stop label stays `no_progress` (tests/test_environment_failures.py). `request` is optional and a contract without it keeps its behavior; quotes are compared with the text only while drafting, never on frozen contracts, and the controller cannot tell whether the request was copied faithfully (tests/test_request_text.py). A refuting majority is final for its version of the work, and a reply that names another version is refused (tests/test_panel_rounds.py). Rerunning checks makes no new version, and one contract review serves one request text (tests/test_panel_identity.py, tests/test_request_draft.py, tests/test_review_once.py). A refused reply never shows the version code that would pass (tests/test_every_case.py). `brief` changes no mission state, writes a file only with `--save`, and must not carry the parent agent's conclusions; it runs git with `--no-ext-diff --no-textconv`, so repository configuration names no command it runs, and reads declared files component-wise without following links, with the size checked before reading (tests/test_untrusted_workspace.py).
