# Running missions

Read this after `init` when a check fails, work was interrupted, a step needs approval or the mission ends. The hints are
enough for the rest. It adds to `SKILL.md` and does not repeat its rules.

## Steps and approvals

Existing authorization covers ordinary work, and autonomous mode adds no approval gates. In controlled mode, low and medium
steps without `needs_approval` run without a gate; set it on EVERY step for full oversight. Never self-approve: record the
user's words verbatim, and never compose or summarize them into a decision. An approval survives `resume` only while contract,
workspace and watched files stay the same; changed scope, commands or checks need a reviewed revision. Independent ready
steps may continue beside a denied one. `deny` answers a presented request; `block` ends the active attempt. Details:
`references/commands-approval-recovery.md`.

## Checks that fail

A check that timed out, was killed, returned 126 or 127 or could not start usually means the environment. `verify` says so
and `status` shows it as the step's `environment_failure`. Look first at what the check needs, such as a running service or a
longer `verify_timeout` through `revise`; a timeout can also be a hang in the work. A crash such as SIGSEGV, or a program the
step itself writes that cannot run, is the work's failure.

Checks run in the pinned workspace, in isolated process groups whose remaining members are cleaned up, so they must not start
persistent background work. After a failure change the relevant tactic; read-only `diagnose` routes the failure and authorizes
no retry. Respect step and mission budgets and never reset counters. A polling timeout does not prove that the execution
failed: retry only reads that are safe to repeat, with bounded backoff. See `references/continuation-and-observability.md`.

## Interrupted or uncertain work

`resume` invalidates completion, also of later steps. Use `start --revalidate` in dependency order: it checks prior work
without executing it again or spending attempts. To retry uncertain work, never replay uncertain side effects: run `recovery`, inspect files and
external outcomes, then `recover` with the current report digest and a resolution:

| Resolution | Then |
| --- | --- |
| `completed` | checks-only revalidation |
| `not_applied` | a budgeted attempt; never for work that did happen |
| `applied_incorrect` | a budgeted corrective attempt, for reversible work without network or external actions that failed verification |
| `partial`, `unknown` | stays blocked |

Never infer completion from a changed file hash.

## Reviews

`coverage --compact` lists open criteria. Each review needs evidence references and the required `--evidence-kind`;
`evidence-audit` shows gaps in the kinds. Only explicitly supported, current criteria allow `finish`, and changed outputs or
inputs need a fresh review. For bug audits, apply `references/review-quality.md`.

## After the mission

Write at most two reusable lessons to `.mission/lessons.md` or the shared store (`store-read`, `store-publish`), using
`templates/lessons.md`. After a stop that is not done, add the failure, the weak criterion if there was one, and one concrete
improvement. Export `metrics` after goal review to `.mission/metrics.jsonl`, once per `exit_id`; unknown counts stay null.
Promotion of recurring lessons: `references/agentic-workflow.md`. Stores, caches and service probes:
`references/reliability-patterns.md`; none of them replaces verification or consent.

## Mission root

Keep contract, state, decision log, lessons and metrics together in one root, `.mission/` by default. With `--mission PATH`,
use PATH for every file you write there, and set `NO_PROGRESS_STATE=PATH/state/call_hashes.txt`. Do not move or merge existing
missions.
