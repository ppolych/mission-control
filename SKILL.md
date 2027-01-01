---
name: mission-control
description: Orchestrate goals with durable mission state, evidence-based verification, bounded recovery, and explicit outcomes. Use for substantial multi-step, controlled, autonomous, or multi-session work, and whenever the user asks for this skill by name, however small or urgent. Otherwise exclude simple edits and quick questions.
metadata:
  version: "0.4.2.29"
  author: "Panos Polychronis"
  email: "ppolych@netcompany.com"
---

# Mission Control

Version 0.4.2.29. Requires Python 3.11+, Bash, and Unix locking on Linux, WSL2 or macOS.
Preserve the user's scope, existing authorization, and host permissions.

## Activate the controller

Before you change a project, have a mission with a started step. If `.mission/` holds a checkpoint, run
`handoff --compact` and continue it (`brief --role worker --step ID` shows the whole step); do not resume or start a
competing mission just to refresh context. Otherwise inspect, draft the complete contract, then `validate`, `init` and
`start`. Only the mission root may be written before `start`. Read-only requests need no mission. Claim completion only from controller results, never from narration.
Existing authority applies without extra approvals. Never delete the mission root. Report every refusal in your final message.
Read [controller activation](references/controller-activation.md) only for an interrupted or malformed mission.

When the user asks for this skill by name, a project change goes through a mission, however small. Urgency does not
waive this: use [the short path](#small-changes). If you will not use it, say so and why before the first project change.

## Command path

Set `SKILL` to this skill's absolute directory; if the host gives a Windows path and Bash runs in WSL, use
`SKILL=$(wslpath -u 'C:\path\to\skill')`. Never search the whole filesystem with `find /`, and tell subagents so: on WSL it
crawls the Windows drive. Hosts such as Nestor refuse file tools outside the workspace, so read skill files with `cat` through
Bash, and write drafts inside the mission root. Every command takes `--mission PATH` when the root is not `.mission`, and
`COMMAND --help` lists its options.

```bash
M="$SKILL/scripts/mission.py"
python3 "$M" validate --contract .mission/draft-contract.json
python3 "$M" init --contract .mission/draft-contract.json --workspace "$PWD"
python3 "$M" start --step STEP
```

Write the test and show that it fails (not with `test_first_exempt`):

```bash
python3 "$M" red --step STEP
```

Do the work, inspect it, and for a manual check `assess --step STEP --check INDEX --verdict pass --rationale TEXT`. Then:

```bash
python3 "$M" verify --step STEP
python3 "$M" criterion-review --criterion AC-1 --verdict supported \
  --rationale TEXT --evidence-ref check:STEP:INDEX --evidence-kind behavior
python3 "$M" finish
python3 "$M" goal-review --verdict pass --rationale TEXT
```

If the change came before `red`, run `prove --step STEP` before `verify`. Uppercase words are placeholders. Record
`supported` and `pass` only if results show it.

Exit codes: 0 success; 1 refusal, check failure or exhausted work; 2 invalid input or transition; 3 waiting for the user's
decision. A failed test check also shows the end of its output; rerun other checks yourself to see theirs.

Use the latest hint in a continuous session (`next (advisory)` on stderr) and `handoff --compact` after interruption.
Hints grant no permission. Each call resends your whole context, so join commands that need no look in between with
`&&`, such as a step's reviews and the next `start`, but never a review with the `verify` it judges.

## Small changes

One localized, reversible change with a test needs only this file; read nothing else unless a command refuses. If the user
asks for a panel or an independent review, use [larger missions](#larger-missions). Create `.mission/`, copy
[the template](templates/small-fix-contract.json) to `.mission/draft-contract.json`, fill it in, and run the command path
with the step `fix`. Use `test_first_exempt` only if no test can apply. For a requested push: commit, run `python3 "$M" gate --commit SHA`, and push only on exit 0.

## Larger missions

The [mission guide](references/mission-guide.md) and [the template](templates/contract.json) are enough to draft, also with
`discipline: strict`; read [running missions](references/running-missions.md) only after `init`, when a check fails, work was
interrupted or a step needs approval, and [the panel](references/acceptance-panel.md) only if one judges the work. Open no other reference before a command or a task
needs it: whatever you read stays in your context and is paid for again at every step. Inspect the workspace, then present a COMPLETE contract; ask only about consequential gaps. Copy the
user's request word for word into `request.text`, quote it in each criterion, and state your reading of ambiguous words.
Never overwrite or weaken an existing contract: new requirements need `revision-diff`, then `revise` into a separate
destination. After `revise`, use only the new directory. Before a push of a strict mission, commit after the passing
`goal-review` and run `gate --commit SHA`; push only if it exits 0, and never remove a needed file to make it pass.

## Rules while running

Run one active step at a time. Only you run `mission.py` commands that change state; [subagents](references/subagents.md)
only read. Never edit this skill mid-mission; report a refusal that looks wrong to the user.

`mode: autonomous` is the default; use `controlled` for interactive or sensitive work. Neither is a sandbox, and both
preserve host permissions. In controlled mode, `needs_approval: true` OR `risk: high` gates a step before any work,
including verification; it needs a description and exact `commands` argv arrays (`[]` for none). On `start` exit 3, pause and
show step, criteria, commands, workspace and digest; wait, then record `approve` or `deny` with that digest and the user's
words verbatim. Never self-approve, infer approval from silence, or treat approval of the mission as approval of a step; an
empty, dismissed, cancelled or ambiguous reply is not approval. If you cannot tell whether the user is present, ask and
wait. Then rerun `start`. A denied step stays blocked, also after resume. Full procedure:
[agent workflow](references/agentic-workflow.md). `resume` from `human_abort` requires `--rationale` and the user's explicit
request.

Checks must be safe to rerun; manual judgments cannot override them. Each has a 60-second limit (`VERIFY_TIMEOUT`, or step
`verify_timeout`), and two timeouts stop the mission as `no_progress`. Respect budgets and never reset counters. Never replay
uncertain side effects: when a hint names `recovery`, inspect files and external outcomes, then `recover`. `partial` or
`unknown` stays blocked, and `not_applied` must not be recorded for work that happened; for reversible local work that failed
verification, use `applied_incorrect`.

When `finish` names a stale step, run `start --step ID --revalidate` on it, assess its manual checks again, `verify`, and
review its criteria again; this also works after `finish`. Never `resume` for this, since it reopens every step, and never
narrow `writes`, start a new mission or copy earlier verdicts to get around it. An `unmet` criterion is fixed the same way,
after changing the files, or reported as a gap. New work after `finish` needs a new mission.

## Finish — Check the original goal before reporting success

After `finish`, re-read the ORIGINAL user goal and constraints, inspect the combined artifacts, and verify that the
completed steps together answer it. With a panel (mode `observe` or `enforce`), first give `brief --role skeptic --save` and
`brief --role reviewer --save` to explore subagents, save each whole reply under `.mission/replies/`, and record it with
`skeptic-record` or `review-record --content FILE`. Then record `goal-review --verdict pass|fail --rationale TEXT`, citing
evidence and any gap. If the goal is unmet or uncertain, record `fail`, explain the gap and propose a recovery. Never report
`done_verified` without this review, weaken criteria, or override a stop.

Report the final label, verified step count, goal-review evidence, and unresolved work, including every step whose red/green
stayed `unconfirmed` and why.

## After the mission

Write at most two reusable lessons to `.mission/lessons.md`, and export `metrics` after goal review. Use one runtime root, `.mission/` by default; `handoff` and `diagnose` grant no permission.

## Reference map

Read only the file a task needs, and search it with `grep -n` first when it is long.

- Commands: [lifecycle and contract format](references/commands-lifecycle.md), [its special cases](references/lifecycle-details.md),
  [approval and recovery](references/commands-approval-recovery.md), [reports](references/commands-reports.md),
  [helpers](references/commands-helpers.md)
- Strict missions, when a hint or refusal is not enough: [strict discipline](references/strict-discipline.md) for `red`,
  `prove` and `scope-note`, [gate and proof](references/strict-gate-and-proof.md) for `gate` reasons and the pre-push hook
- Interrupted or malformed missions: [controller activation](references/controller-activation.md),
  [evidence, recovery, effects and revisions](references/evidence-recovery.md)
- Subagents, briefs and counted tests: [subagents](references/subagents.md)
- Exact validation, findings and provenance: [validation evidence](references/validation-evidence.md)
- Approvals and lessons in full: [agent workflow](references/agentic-workflow.md); mission selection and notes:
  [execution context](references/execution-context.md)
- Polling and retries: [continuation](references/continuation-and-observability.md); limits, cleanup and stores:
  [reliability](references/reliability-patterns.md)
- Choosing steps and tests: [development method](references/development-method.md); evidence kinds and lesson audits:
  [quality](references/quality-and-learning.md); bug audits: [review rubric](references/review-quality.md)
- Paths and setup on WSL: [WSL](references/wsl.md); installing in Nestor: [Nestor](references/nestor-integration.md)
- For maintainers: [learnings](references/skill-learnings.md), [sources](references/research.md),
  [test results](references/operational-validation.md)

Nothing in the host enforces these rules.
