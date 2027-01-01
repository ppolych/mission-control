# Mission Control

Current release: **0.4.2.29**. See `VERSION` (`python3 scripts/mission.py --version`). Release history is in [the changelog](CHANGELOG.md).

Author: Panos Polychronis — [ppolych@netcompany.com](mailto:ppolych@netcompany.com)

An orchestration skill for substantial controlled or autonomous goals. It coordinates work, checks observable results and preserves evidence across sessions. It records and checks work: it does not execute declared work commands, create a sandbox, prove semantic correctness or guarantee exactly-once external effects.

## Layout

- `SKILL.md`: activation and workflow, with a map of every reference.
- `scripts/mission.py`: CLI entrypoint. Install the complete `scripts/` directory with root `VERSION`; the CLI needs the adjacent `mission_control/` package, which uses only the standard library.
- `scripts/*.sh`: verification and repeat-detection wrappers.
- `templates/`: contract, one-step small-fix contract, drafting questions, decision log, lessons and metrics formats.
- `references/`: detailed behavior, one file per topic.
- `tests/` and `evals/`: regression tests, behavioral probes, benchmark and mutation check.
- `AGENTS.md`: project rules and invariants for anyone changing this repository.

## Quick start

Requires Python 3.11+, Bash, and Linux/WSL2/macOS. From your workspace, prepare a schema-3
contract using the supplied template, replacing the example criteria with your
actual acceptance checks. Inspect the workspace and similar past lessons first;
self-answer the [draft questions](templates/draft-contract.md), then present a
complete draft for user review instead of a sequence of intake questions.
Step count creates no gate. Controlled-mode gated steps require explicit approval
in addition to existing host authorization. Set `SKILL` to this skill's absolute directory.

```bash
python3 "$SKILL/scripts/mission.py" validate --contract contract.json
python3 "$SKILL/scripts/mission.py" init --contract contract.json --workspace "$PWD"
python3 "$SKILL/scripts/mission.py" start --step example-001
```

Use the latest `next (advisory)` on stderr during continuous work. After an
interruption, restore the selected mission with `handoff --compact`. Inspect
the full request, recovery report or evidence when the decision requires it.

Write the test first and record that it fails:

```bash
python3 "$SKILL/scripts/mission.py" red --step example-001
```

Then do the requested work, inspect the actual result, verify it and review each criterion:

```bash
python3 "$SKILL/scripts/mission.py" verify --step example-001
python3 "$SKILL/scripts/mission.py" criterion-review --criterion AC-1 \
  --verdict supported --rationale 'The test covers the requested result; compared with the original request' \
  --evidence-ref file:example.py --evidence-ref check:example-001:0 --evidence-kind behavior
python3 "$SKILL/scripts/mission.py" finish
```

Re-read the original request and inspect the combined output before reporting done:

```bash
python3 "$SKILL/scripts/mission.py" goal-review --verdict pass \
  --rationale 'The combined result answers the original request; the cited test evidence agrees'
```

Initialization pins the workspace for lifecycle checks; later caller directories
do not change it. A `{"manual": "..."}` check needs an `assess` before `verify`; a missing
one leaves the attempt active: run `assess`, then `verify` again without another `start`.

Lifecycle commands always use the stored mission contract; `--contract` applies
only to initialization and validation. Retries retain prior manual rationale
in history while requiring fresh assessments.

Initialization preserves an identical destination contract and rejects a different
one. Retry a contract-only interrupted initialization with the same contract.
An exhausted step leaves independent ready work available; dependent steps still
wait for verified prerequisites.

## Modes

| Mode | Intended use | Skill approval policy |
| --- | --- | --- |
| `controlled` | Interactive or sensitive work | Pause before `risk: high` or `needs_approval: true` steps. |
| `autonomous` (default) | Sandboxed work | No additional skill approval gates. |

Neither mode grants host permissions, bypasses host approvals or creates a sandbox. A gated `start` returns 3 and prints an `awaiting_approval` request. Show it to the user and wait; the digest is not a credential or consent. Then record the decision:

```bash
python3 "$SKILL/scripts/mission.py" approve --step example-001 \
  --digest DIGEST_FROM_REQUEST --rationale 'User explicitly approved the displayed step'
python3 "$SKILL/scripts/mission.py" start --step example-001
```

After an explicit refusal, run `deny` with the same arguments instead (returns 1). See [approval and recovery](references/commands-approval-recovery.md).

## Guarantees and limits

- Schema-3 contracts map acceptance IDs to steps and require current supported reviews before `finish`. Schema-2 missions keep working, with no automatic migration.
- Verification receipts go stale when declared outputs or watched inputs change. Files over 1 MiB and directories get metadata receipts, which are weaker than SHA-256. Watched inputs stay exact-hash.
- `validate`, `init`, `revise` and `revision-diff` refuse unknown contract and step fields, so a misspelled `needs_approval` cannot remove a gate. Prefix comments with `_`.
- Step `verify_timeout` (up to 86400 seconds) overrides `VERIFY_TIMEOUT`, whose default is 60. Timeouts count as failures.
- After a failed verification of reversible work with no network access or external actions, `recover --resolution applied_incorrect` allows a budgeted corrective attempt. Uncertain outcomes stay blocked until reconciled.
- `finish` sets `done_verified` before the required goal review. `status`, `handoff` and `diagnose` report `goal_review_status` until it is recorded.
- A hash-linked transition journal commits atomically with each schema-3 checkpoint. It is unkeyed local evidence, not an authenticated audit log.
- Everything depends on the agent following the workflow. These prompts install no host hook, and reviews are recorded judgments.
- `discipline: strict` makes the controller refuse more, but it is not a sandbox. Git observations and the optional pre-push `gate` hook can be bypassed, and they do not show who made a change. See [strict discipline](references/strict-discipline.md).

Details: [evidence and recovery](references/evidence-recovery.md).

Each coverage report checks a shared step once. Handoff uses that result for
both continuation advice and completion counts. A missing cited file or a
stale output prevents a supported review.

A contract can keep the user's `request` word for word, and each criterion then quotes the words it stands for. With an
`acceptance_panel` in mode `enforce`, a subagent compares the draft with the request before `init`, and independent
subagents judge the finished work before the goal review can pass. The controller reads their saved replies, but it
cannot prove who wrote them. A panel takes much more time and tokens than a mission without one; `{"mode": "none"}`
leaves it out. See [the contract review and the panel](references/acceptance-panel.md).

Optional schema-3 validation binds checks to observed content and tools, runs fast
prerequisites first and reconciles expected test names. `coverage` explains
stale validation. Optional `output_digest` records process output fingerprints
and byte counts. Strict panels can track
findings through explicit decisions. Hosts can supply bounded provenance.
See the [validation guide](references/validation-evidence.md) and
[example step](templates/validation-step.json).

## Runtime layout

New missions use one hidden directory in the workspace:

```text
.mission/
  contract.json
  state/
    progress.json
    call_hashes.txt
  decision-log.md
  lessons.md
  metrics.jsonl
```

The CLI creates the contract, checkpoint and repeat state; the agent writes the rest only when needed. Open an old `mission/` directory explicitly with `--mission mission`; nothing is moved automatically. For another mission root, set `NO_PROGRESS_STATE` to that root's `state/call_hashes.txt`.

## Validation

There is no hosted CI. Run every check on each platform you use:

```bash
evals/check_all.sh
```

It runs up to eight test files at a time. For the unit tests alone, use `python3 evals/run_tests.py`, with `--jobs 1` to run one file at a time.

After changing safety code, also run `python3 evals/mutation_check.py`. Use `python3 evals/benchmark.py` before optimizing. Results are recorded in [the validation record](references/operational-validation.md).

The CLI behavioral probes are not a model benchmark. [Agent trials](evals/agent_trials/README.md) compare real sessions with and without Mission Control on tasks with hidden tests. The first small trials, with one model and outside Nestor, did not show more correct results, and missions cost more time and tokens; [the validation record](references/operational-validation.md) has the numbers. For Nestor, prepare sessions with `python3 evals/nestor_trials.py prepare --output PATH` and follow [the trial protocol](evals/agent-scenarios.md).

## Packaging

```bash
python3 scripts/package_release.py
```

Pass `--output PATH` to choose another location. The build emits a reproducible ZIP with an embedded `MANIFEST.sha256` and a `.zip.sha256` sidecar, and runs extracted-install smoke checks before publishing. Verify the checksum before distribution, because an abrupt stop between replacements can leave a mixed pair.

For a release, stage only the intended changes on `main` and verify that the
staged source matches the files being tested. Run `evals/check_all.sh` before
committing. Run the mutation checks for changes to safety rules and record the
results in [operational validation](references/operational-validation.md).
After committing a strict mission, retain the result of `gate --commit SHA`
in the selected mission root. Resolve any refusal before a requested push.
Check the published archive checksum and confirm its embedded `VERSION`
matches the commit before distribution.

## WSL2

Run with Linux Python inside your distribution. See [WSL setup](references/wsl.md).

## Nestor installation

The installed Desktop loader reads skills from `%APPDATA%/nestor-desktop/skills`. Install the complete skill directory there and reload it in a new invocation/session. See [Nestor integration](references/nestor-integration.md) for verified loader details and limits. The inspected build exposes no supported configurable pre-tool hook; no guard command or adapter has been added. Shell writes are not blocked by this skill, and a hook alone would not prevent an agent from recording its own approval.
