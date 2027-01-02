# Strict discipline

## Contents

- What each level guarantees
- Declaring it
- Step outcomes
- Test-first evidence
- Scope observation
- Commit gate

Contracts with `"discipline": "strict"` get the rules below, and the template enables it.
Contracts without the field behave as before, and frozen contracts are never upgraded.

## What each level guarantees

| Level | Includes | What it means |
|---|---|---|
| Enforced by the controller | Refusals from `validate`, `red`, `verify` and `gate`, based on bytes, exit codes and recorded state | Applies only when the CLI is called. State is local and unkeyed, so this is no security boundary against an agent that edits it |
| Heuristic | Git observations, `failure_matches`, the list of trivially true checks | Evidence, not proof. False positives and negatives are possible |
| Agent statement | `--already-satisfied`, exemptions, `test-first-note`, `scope-note`, assessments | Recorded and shown in reports, never verified |
| Guidance | The development method reference, contract and result review | Depends on the agent following it; measure it with real trials |

Nothing here is a sandbox. An agent can drop the field in a new contract, skip the CLI or edit local state.

## Declaring it

```json
{"schema_version": 3, "discipline": "strict", "workspace_isolation": "shared"}
```

Each step that writes declares one of these:

```json
"test_first": {"command": ["python3", "-m", "unittest", "tests.test_x"],
               "failure_matches": "AssertionError",
               "test_paths": ["tests/test_x.py"]}
```

```json
"test_first_exempt": {"kind": "docs", "reason": "Wording only"}
```

Exemption kinds are `docs`, `config`, `exploratory`, `low_impact`, `not_reproducible` and
`not_applicable`. A small change needs only this one line.

Use `validate --advisory` to review `docs` or `config` exemptions that mention
source files. Read-only projections can have behavior worth testing, including
freshness, omission limits, and unchanged checkpoint bytes.

**Manual-only exception.** A step with no automated check is accepted only when the step itself declares
`"manual_only": {"reason": "why no automated check is possible"}`. It cannot be supplied on the command
line. The result reads `manual_evidence_only: agent assessment, not automated verification`, with the
reason, in `verify`, `handoff` and `gate`. It never counts as automated verification and cannot support
`behavior` or `integration` evidence. A manual-only step without the exception is refused, and adding the
exception to a running mission needs `revise`.

`validate` also refuses a short list of always-true checks, such as `true`, `:`, `exit 0` and
`sh -c true`. That list is finite and says nothing about check quality.

`validate` also refuses a check that repeats an external action. When a step declares an external action, a
network effect or `reversible: false`, a check whose text exactly equals a declared action or command would
rerun on every `verify`, so check the result with a read-only command. This is an exact-text heuristic: a
reworded command is not detected, and frozen contracts are not rechecked.

New strict drafts also refuse an `exit0` check or `test_first` command whose program is a bare name not on
`PATH`, and a `watch` entry that is a directory in the workspace or ends in `/`. Both would otherwise fail only at `verify`, after
the contract is frozen. A program a step creates needs a path such as `./bin/tool`. The `PATH` lookup runs where
`validate` runs, so a tool installed later is not seen.

New strict drafts also refuse a `test_first` command that is not a test runner whose tests `verify` can count,
unless `test_first.uncounted_reason` says why; in missions whose `status` records a `controller`, `verify` fails
a `test_first` command that passed but ran no tests. `init` and `revise` refuse template text starting with
`Replace with`. The subagents reference, `references/subagents.md`, has the runner list and the tiers.

After `revise`, the new mission keeps its parent's base and records the writes of every step a parent mission
started. A step redone with `--already-satisfied` then does not make `gate` refuse those files as work from
before the mission; files no mission in the chain started are still refused.

`test_paths` must be inside `effects.writes`, including an existing test the step should not change. Listing
it does not require a change: once `red` has run, `verify` refuses a test file that changed without a
`test-first-note`.

`effects.uncommitted` optionally lists declared writes that do not belong in a commit, such as generated
files. See the gate table in `references/strict-gate-and-proof.md`.

## Step outcomes

`verify` refuses a step whose declared writes never changed from the baseline of its first attempt.
Checks-only revalidation is exempt.

When the requested state already exists, no artificial change is needed:

```bash
python3 "$SKILL/scripts/mission.py" verify --step STEP --already-satisfied --rationale TEXT
```

All checks must still pass. It is refused if a declared write did change. The outcome is recorded as
`no_change` with the rationale and is visible in reports. It is an agent statement: it can be misused, but
not invisibly.

`behavior` and `integration` evidence needs a `check:STEP:INDEX` reference to an automated check.

## Test-first evidence

Flow within one step: `start`, write the test, `red`, implement, `verify`.

`red` runs the declared command on the active step and spends no attempt. It records a nonzero exit, unless
the command timed out, died from a signal or returned 126 or 127, its runner said that it ran no tests, or no
declared test file exists yet. In a long output, `failure_matches` searches the
first and last MiB. It stores the exit status, the match result
and digests of the test files, never the output. `failure_matches` is a heuristic: it shows the output
resembled what was expected, not that the intended assertion failed. Without it the record says `exit_only`.
A new function often fails with an import error, so the small-fix template omits it.

`verify` records `red_green`:

| Value | Meaning |
|---|---|
| `confirmed` | A red exists, test files are unchanged since it, and the implementation changed since it |
| `confirmed_against_base` | No red confirms the work, but a current `prove` showed the tests fail without the implementation |
| `unconfirmed` | A note explains the missing sequence, or revalidation found the previous evidence no longer applies |
| `not_applicable_no_change` | Outcome was `--already-satisfied` |

Checks-only revalidation refreshes the counts and checks the recorded red and
base proof against the current files. If a changed test invalidates the earlier
evidence, `status` shows the reason under `discipline_outcome.revalidation_reason`
or the recorded `test_first_notes`. The final guidance and gate use the refreshed label.

A step interrupted before its first pass has no outcome yet. When checks alone complete it, `verify` still
observes the scope, requires a changed write or `--already-satisfied`, and records `red_green`; without a red,
a note or a `prove`, which is allowed there, the label is `unconfirmed`. If the work turns out not to have been
applied, `block` the step and reconcile it again.

Handling a wrong or changed test never requires undoing work:

| Case | What to do |
|---|---|
| Test is wrong and implementation has not begun | Fix it and run `red` again; history is kept |
| Test legitimately changes after implementation began | `prove --step STEP` after the work, or `test-first-note --step STEP --reason TEXT`, whose result is `unconfirmed` |
| Implementation began before `red` | Same: `prove` after the work, or the note |
| Test-first turned out to be unsuitable | `revise` with an exemption |

Neither the controller nor these documents ask for the workspace to be reverted. `prove --step STEP`, on the active step
after the work, shows the same thing in a temporary copy: the tests must pass there on the current files and fail once the
implementation is put back as it was at the mission base. It spends no attempt. It also works on a verified step whose label
is `unconfirmed`, while its checks are current and before `finish`: the label is then updated, and its criteria are reviewed
after that, because a review also covers this record.

| Result | Meaning |
|---|---|
| `red_against_base` | The control passed and the run without the implementation failed |
| `not_red` | Both runs passed: the tests do not show that the implementation works |
| `inconclusive` | The copy could not be made, the control did not pass, or the second run timed out, died from a signal, could not start or failed differently from `failure_matches` |

Only a proof of the current files counts: any later change to them makes it stale. A current `not_red` or `inconclusive`
still needs `test-first-note` or a new `prove`, and `finish` names each `not_red` step. What makes a proof inconclusive is in
`references/strict-gate-and-proof.md`.

`confirmed` and `confirmed_against_base` do not show the test is good: they show it fails without the work.

## Scope observation

Strict steps snapshot `git status` and HEAD at `start` and again before checks run, so files made by the
checks are not attributed to the work. Git shows that a path changed, not who changed it, so every observed
path keeps `ownership: unverified`.

| Situation | Recorded | `verify` |
|---|---|---|
| Default: changed path outside declared writes | `observed` with unverified ownership | Passes and reports it |
| Path was already dirty, or HEAD moved | Same, with the doubt named | Passes and reports it |
| Contract declares `workspace_isolation: dedicated` | Same | Refuses before checks; nothing is reverted |
| Outside git, git failed, over 1000 changed paths | `status: unavailable` with the reason | Passes and says the check was not performed |

`dedicated` is the operator's statement that nothing else uses this workspace, such as a separate worktree.
The refusal rests on that statement, not on proof about a process. Mission Control creates no worktrees.

An attempt that ends in `block` or `resume` keeps its undeclared changes: the next `verify` reports them, or
refuses in a dedicated workspace, until the path is back as that attempt found it. A revision made during such an
attempt inherits them.

`scope-note --path P --disposition mine|not_mine|unknown --rationale TEXT` records a statement, not proof. A directory as `P`
covers the paths below it that have no statement yet, and `.` all of those; changing a statement, also `unknown`, takes its exact path.
It changes no file, verification or stop reason, and accepts only an observed path.

| Current | Event | New | Effect on `gate` |
|---|---|---|---|
| `open` | No note, or `unknown` | `open` | Does not pass |
| `open` | `not_mine` | `stated_not_mine` | Observation no longer blocks |
| `open` | `mine` | `stated_mine` | Observation no longer blocks; a committed path is still out of scope until `revise` |
| `stated_*` | `unknown` | `open` | Does not pass |
| `stated_*` | Path content changed after the note | `open` | Does not pass |
| Any | `revise` declaring the path | Removed from observations | Judged as a declared write |

The latest statement applies, and every note stays in history and the journal.

A link is observed by its target, never through it. Bytecode in `__pycache__` is not work and is left out of a
declared directory. The scope check ignores it too, unless git tracks it or a commit adds it.

Changes inside a submodule, or in another repository that lies in the workspace, are named file by file, such as
`vendor/lib.py`. The directory itself, `vendor`, is named when its commit changed.

**Limits.** Ignored files, changes outside the workspace, and a write undone within the step are not seen.
Outside git nothing is observed. Repository configuration such as a clean filter can still run during
`git status`; `core.fsmonitor` is disabled, but this does not protect against a hostile repository.

## Commit gate

Keep the push outside the mission: `finish`, `goal-review`, commit, `gate --commit SHA`, then push only on exit 0. `gate` is
read-only and needs `done_verified`, a passing goal review, current coverage, a satisfied panel when enforced, a completed scope
check for every step, no open scope observation, and a commit whose changed paths are all declared writes with the content that
was verified. Otherwise it exits 1 with a reason per item. Never drop a needed file, such as `.gitignore`, to pass: declare it
through `revise`, or report the result as not certified. The meaning of each reason, and the optional pre-push hook, are in
`references/strict-gate-and-proof.md`.
