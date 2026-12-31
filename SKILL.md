---
name: mission-control
description: Orchestrate goals with durable mission state, evidence-based verification, bounded recovery, and explicit outcomes. Use for substantial multi-step, controlled, autonomous, or multi-session work, and whenever the user asks for this skill by name, however small or urgent. Otherwise exclude simple edits and quick questions.
metadata:
  version: "0.4.2.29"
  author: "Panos Polychronis"
  email: "ppolych@netcompany.com"
---

# Mission Control

Version 0.4.2.29. Requires Python 3.11+, Bash, and Unix locking on Linux, WSL2,
or macOS. For WSL paths and setup, read [WSL guidance](references/wsl.md).
Preserve the user's scope, existing authorization, and host permissions.

## Activate the controller

Loading this skill is not initialization. For an authorized project-changing
mission, select one absolute `.mission/` root and inspect its contract/checkpoint.
Existing checkpoint: use a successful `handoff --compact` to restore the
current attempt; do not resume or create a competing mission to refresh context.
No checkpoint: inspect, draft the complete contract, then successfully
`validate → init`. Preserve interrupted initialization and malformed existing data.
Before project mutations, require successful `start` or current proof that the
matching step is already `in_progress`; revalidation permits checks only. Bootstrap
metadata may be written in the selected mission root. Read-only investigation
requires no initialization and must remain read-only when requested.
After work, supply evidence-based `assess` when required and run `verify`; report
completion only from successful controller results/current state, never from skill
loading or narration. Existing authority applies without extra routine approvals.
Never delete the mission root. Report every refusal in your final message.
Follow [controller activation](references/controller-activation.md) for branching,
failures and proof. These are agent rules, not a host enforcement hook.

When the user asks for this skill by name, a project change goes through a mission,
however small. Urgency does not waive this: use [the short path](#small-changes).
If you will not use it, say so and why before the first project change.

## Command path

Set `SKILL` to this skill's absolute directory; if the host gives a Windows path and Bash runs in WSL, use `SKILL=$(wslpath -u 'C:\path\to\skill')`. Never search the whole filesystem with `find /`, and tell subagents so: on WSL it crawls the Windows drive. Hosts such as Nestor refuse file tools outside the workspace, so read skill files with `cat` through Bash, and write every draft contract inside the mission root. Every command takes `--mission PATH` when the mission root is not `.mission`; `--help` lists all commands and flags.

```bash
python3 "$SKILL/scripts/mission.py" validate --contract .mission/draft-contract.json
python3 "$SKILL/scripts/mission.py" init --contract .mission/draft-contract.json --workspace "$PWD"
python3 "$SKILL/scripts/mission.py" start --step STEP
```

Do the step's work and inspect the actual result, then continue:

```bash
python3 "$SKILL/scripts/mission.py" assess --step STEP --check INDEX --verdict pass --rationale TEXT
python3 "$SKILL/scripts/mission.py" verify --step STEP
python3 "$SKILL/scripts/mission.py" criterion-review --criterion AC-1 --verdict supported \
  --rationale TEXT --evidence-ref check:STEP:INDEX --evidence-kind content
python3 "$SKILL/scripts/mission.py" finish
python3 "$SKILL/scripts/mission.py" goal-review --verdict pass --rationale TEXT
```

Exit codes: 0 success; 1 refusal, check failure or exhausted work; 2 invalid input
or transition; 3 waiting for a controlled-step decision. Failed checks report their
index and exit status, not their output; rerun the check yourself to diagnose it.

Use the latest hint in a continuous session (`next (advisory)` on stderr).
Read `handoff --compact` after interruption or a missing hint. Inspect detailed
evidence for decisions. Hints grant no permission. Uppercase words are placeholders.
Each call costs a turn: join commands that need no look in between with `&&`, such as
a step's reviews and the next `start`, but never a review with the `verify` it judges.

## Paths

| Path | Use | Detail |
| --- | --- | --- |
| Small fix | One localized, reversible change with a test | [Small changes](#small-changes) |
| Standard | Ordinary multi-step work | [Larger missions](#larger-missions) |
| Strict | Work needing stronger scope and regression evidence (`discipline: strict`) | [strict discipline](references/strict-discipline.md) |

## Small changes

This is the flow for one small change; read nothing else unless a command refuses.
If the user asks for a panel or an independent review, use [larger missions](#larger-missions). Fill in [the template](templates/small-fix-contract.json) as
`.mission/draft-contract.json`; use `test_first_exempt` only if no test can apply.

```bash
M="$SKILL/scripts/mission.py"
contract=.mission/draft-contract.json
python3 "$M" validate --contract "$contract"
python3 "$M" init --contract "$contract" --workspace "$PWD"
python3 "$M" start --step fix
python3 "$M" red --step fix
```

Create `.mission/` and write the edited template to `$contract` first, and any missing test before `red`. Make the change only now, then:

```bash
python3 "$M" verify --step fix
python3 "$M" criterion-review --criterion AC-1 --verdict supported --rationale TEXT --evidence-ref check:fix:0 --evidence-kind behavior
python3 "$M" finish
python3 "$M" goal-review --verdict pass --rationale TEXT
```

If the change came before `red`, run `prove --step fix` before `verify`.

Record `supported` and `pass` only if results show it. For a requested push: commit,
run `python3 "$M" gate --commit SHA`, and push only on exit 0.

## Larger missions

Read the [mission guide](references/mission-guide.md) to draft and [running missions](references/running-missions.md) only after `init`. Inspect the workspace, then self-answer [the draft template](templates/draft-contract.md) and present a COMPLETE contract from [the template](templates/contract.json), read again just before drafting. Copy the user's request word for word into `request.text`, quote it in each criterion, and state your reading of ambiguous words; ask only about consequential gaps. Run `validate`, then `init`. Never overwrite or weaken an existing contract: new requirements need `revision-diff`, then `revise` into a separate destination. A strict mission stops before a push: after `finish` and a passing `goal-review` commit, run `gate --commit SHA` and push only if it exits 0; never remove a needed file to make `gate` pass — report what it refused instead.

## Rules while running

Use `mode: controlled` for interactive/sensitive work and `autonomous` for
sandboxed/CI work (the default). Neither creates a sandbox; both preserve host
permissions.

Run `start → work → assess/verify → recover → finish`, one active step at a time. Only you run `mission.py`
commands that change state; [subagents](references/subagents.md) only read. Never edit this skill mid-mission; report
a refusal that looks wrong to the user.
In controlled mode, `needs_approval: true` OR `risk: high` gates a step before any
work, including verification; declare a nonblank description and exact work
`commands` argv arrays (`[]` for none). On `start` exit 3, pause and show step,
criteria, commands, workspace and digest; wait for the user's decision and record
`approve` or `deny` with that digest and the user's words verbatim. Never self-approve,
infer approval from silence, or treat the mission's initial approval as a step
approval; an empty, dismissed, cancelled or ambiguous reply is not approval. If you
cannot tell whether the user is present, ask and wait. After approval, rerun `start`;
approval does not itself start work. Full procedure: [agent workflow](references/agentic-workflow.md).

Approvals bind to the request, contract and workspace. Denied steps stay blocked without automatic retry, including after resume.
`resume` from `human_abort` requires `--rationale` and the user's explicit request.

Checks must be safe to rerun; manual judgments cannot override them. Each has a 60-second limit (`VERIFY_TIMEOUT`, or step
`verify_timeout`), and two timeouts stop the mission as `no_progress`. Respect budgets and never reset counters. Never replay
uncertain side effects: use `recovery`, inspect files and external outcomes, then `recover`. `partial` or `unknown` stays blocked,
and `not_applied` must not be recorded for work that happened; for reversible local work that failed verification, use `applied_incorrect`. Only supported, current criteria allow schema-3 `finish`.
When `finish` names a stale step, inspect `coverage --compact` and run `start --step ID --revalidate` on that step,
assess its manual checks again, `verify`, and review its criteria again. Never narrow `writes`, start a new mission or
copy earlier verdicts to get around it. After `finish`, the same command reopens the mission for that step alone;
never `resume` for this, since it reopens every step. Mission setup is not a step; new work after `finish` needs a
new mission.

## Finish — Check the original goal before reporting success

After `finish`, re-read the ORIGINAL user goal and constraints, inspect the
combined artifacts, and verify that the completed steps together answer it.
With `acceptance_panel`, first give `brief --role skeptic --save` and `brief --role reviewer --save` to explore subagents;
record each whole reply, saved under `.mission/replies/`, with `skeptic-record` or `review-record --content FILE`.
Record the assessment with `goal-review --verdict pass|fail --rationale TEXT`,
citing artifact/check evidence and any gap; step completion alone is
insufficient. If the goal is unmet or uncertain, record `fail`, which changes
the outcome to `blocked`; explain the gap and escalate with a recovery proposal.
Do not silently report `done_verified`, weaken criteria, or override a stop.
`goal_review_status: missing` in `status`, `handoff` and `diagnose` means the
mission is not yet reportable as done.

Report the final label, verified step count, goal-review evidence, and unresolved
work, including every step whose red/green stayed `unconfirmed` and why.

## After the mission

Write at most two reusable lessons to `.mission/lessons.md`, and export `metrics` after goal review. Use one runtime root, `.mission/` by default; `handoff` and `diagnose` grant no permission.

## Reference map

Read only the file a task needs.

| Need | Reference |
| --- | --- |
| Commands, contract format, checks, goal review | [lifecycle commands](references/commands-lifecycle.md) |
| Approvals, transitions, evidence, budgets | [approval and recovery commands](references/commands-approval-recovery.md) |
| Status, handoff, metrics, audits | [report commands](references/commands-reports.md) |
| Stores, service health, impact, cache, containment | [helper commands](references/commands-helpers.md) |
| Schema-3 evidence, recovery, effects, revisions | [evidence and recovery](references/evidence-recovery.md) |
| `discipline: strict`, `red`, `scope-note`, `gate`, pre-push hook | [strict discipline](references/strict-discipline.md) |
| Splitting steps, choosing tests, review in proportion to risk | [development method](references/development-method.md) |
| Drafting a larger mission | [mission guide](references/mission-guide.md) |
| Running rules, lessons, stores | [running missions](references/running-missions.md) |
| Panels, counted tests | [subagents](references/subagents.md) |
| Exact checks, findings, provenance | [evidence](references/validation-evidence.md) |
| Starting safely before project changes | [controller activation](references/controller-activation.md) |
| Drafting, final review, lessons | [agent workflow](references/agentic-workflow.md) |
| Mission selection, briefs, decisions | [execution context](references/execution-context.md) |
| Progress, polling, retries | [continuation and observability](references/continuation-and-observability.md) |
| Limits, process cleanup, circuit breakers | [reliability patterns](references/reliability-patterns.md) |
| Evidence kinds, baselines, lesson audits | [quality and learning](references/quality-and-learning.md) |
| Bug audits | [review rubric](references/review-quality.md) |
| Promoting recurring lessons | [skill learnings](references/skill-learnings.md) |
| WSL paths and setup | [WSL guidance](references/wsl.md) |
| Design sources and limits | [research](references/research.md) |
| Recorded test results | [operational validation](references/operational-validation.md) |

Read [Nestor integration](references/nestor-integration.md) when installing or assessing host enforcement. The inspected Nestor build has no configurable pre-tool hook, so no guard is installed. Shell writes remain outside enforcement; a hook alone would not prevent self-approval.
