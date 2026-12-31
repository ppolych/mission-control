# Running missions

Read this after `init` for a mission larger than one small change. It holds the detail behind `SKILL.md`, whose rules
still apply.

## Contents

- [Run a mission](#run-a-mission)
- [Learn from a mission](#learn-from-a-mission)
- [Shared stores and observations](#shared-stores-and-observations)
- [Mission root and continuation](#mission-root-and-continuation)

## Run a mission

Use `mode: controlled` for interactive/sensitive work and `autonomous` for
sandboxed/CI work (the backward-compatible default). Both preserve host
permissions and existing authorization; neither creates a sandbox.

Run `start → work → assess/verify → recover → finish`, one active step at a time.
In controlled mode, `needs_approval: true` OR `risk: high` requires a gate BEFORE
work, including verification. Declare a nonblank description and exact work
`commands` argv arrays (`[]` for no commands). On `start` exit 3, pause and show
the exact step, criteria, command arrays, pinned workspace and request digest;
wait for explicit user approval or denial. Only then record `approve` or `deny`
with that digest and the user's decision as rationale. Never self-approve,
infer approval from silence, or treat the mission's initial approval as a step
approval. An empty, dismissed, cancelled or ambiguous reply is not approval: ask
again or keep waiting. Record the user's words verbatim as the rationale; never
compose or summarize them into a decision. If you cannot tell whether the user is
present, ask and wait. After approval, rerun `start`; approval does not itself start work.

Approvals persist across resume only for the same contract/workspace digest.
Changed scope/commands/checks require a new reviewed mission revision. Denied
steps remain blocked without automatic retry, including after resume; independent
ready work may continue. Low/medium steps without `needs_approval` run without
this gate; set it on EVERY step for full oversight. Autonomous adds no skill
approval gates. Stop at verified completion or an explicit stop label. Details:
`references/commands-approval-recovery.md`.
This is an agent workflow, not a scheduler or extra permission for external actions.
`resume` from `human_abort` requires `--rationale`; use it only after the user explicitly
asks to continue.

Each check defaults to a 60-second limit (`VERIFY_TIMEOUT`). Set step `verify_timeout`
in the contract for slower suites, because two timeouts stop the mission as `no_progress`.
A check that timed out, was killed by a hangup, interrupt, kill or termination signal, returned 126 or 127 or
could not start usually means the environment: `verify` says so, `status` shows it as the step's
`environment_failure`, and after a `no_progress` stop `next_action` names it for the step that stopped the mission.
Look first at what the check needs, such as a running service or a longer timeout through `revise`; a timeout can
also be a hang in the work. A crash signal such as SIGSEGV or SIGABRT, or a program the step itself writes that
cannot run, is the work's failure and is not marked. The stop label stays `no_progress`.
Checks must be safe to rerun and use the pinned mission workspace. JSON argv
arrays remain exact. Deterministic checks fail fast and cannot be overridden
by manual judgments. Verification runs in isolated process groups and cleans
up their remaining members; checks must not start persistent background work. Missing assessments leave the attempt active; assess and
verify again. Use read-only `diagnose` for recorded-fact failure routing; it authorizes no
retry. Change relevant tactics and retain evidence.
Context-based repeat detection is a heuristic, not proof of unchanged conditions.
Respect step/mission budgets and existing no-progress stops; never reset counters.
Distinguish progress, verified live waits, and no progress. Polling timeouts do not
prove execution failure. Retry only confirmed transient read/poll failures with
bounded backoff; never replay uncertain side effects. See
`references/continuation-and-observability.md`.
Use `handoff` for a concise checkpoint-derived transfer summary; revalidate
current state before continuing. For bug audits, apply `references/review-quality.md`.

After `finish`, further project changes need a new mission or a revision; record manual verdicts only
from inspection in the current mission, never by copying an earlier one.

Use `block` only for an active step; `deny` applies to a presented approval request.
Resume invalidates completion, including downstream
steps; inspect interrupted external actions before any retry. Use
`start --revalidate` in dependency order to check prior work without executing
it again or consuming execution attempts. Never repeat external side effects
just because a session was interrupted.

Schema 3 records an atomic transition journal. Before retrying uncertain work,
use `recovery`, inspect both files and external outcomes, then `recover` with
the current report digest and an evidence-linked resolution. `completed` permits
checks-only revalidation; `not_applied` permits a budgeted attempt; `partial` or
`unknown` stays blocked. After a failed verification of reversible work with no
network access or external actions, use `applied_incorrect` to spend a budgeted corrective attempt;
do not record `not_applied` for work that did happen. Never infer completion from a changed file hash.

After step verification, use `coverage --compact` and `criterion-review` with evidence
references and required `--evidence-kind` declarations. Use `evidence-audit` to
inspect proof-type gaps. Only explicitly supported, current criteria allow schema-3 finish;
unmet or unverified criteria do not pass. Changed outputs/inputs or revalidation
require fresh review. Keep revisions in separate directories; present the diff
and preserve the parent's frozen contract, evidence and budgets.

## Learn from a mission

After each mission, write at most two reusable lessons to `.mission/lessons.md`
or the established shared store, using `templates/lessons.md`.
On non-done exits add a brief retro: failure, weak/ambiguous criterion (or none),
and a concrete next-time improvement. Export `metrics` after goal review for a checkpoint/journal-derived exit snapshot;
retain it in `.mission/metrics.jsonl` deduplicated by exit_id. Unknown host usage
and human intervention counts stay null. See `templates/metrics-entry.json`.

After every five distinct missions with exit records, review recurring lessons
in `references/skill-learnings.md`. Promote only supported,
scoped corrections; future behavior changes require tests and a documented release bump.
See `references/agentic-workflow.md` for counting and retention.

## Shared stores and observations

Use `store-read`/`store-publish` for cooperative digest-checked publication of
shared lessons; merge conflicts instead of overwriting. Observe checkpoint/journal
size limits and preserve full histories before revisions. Optional `service-*`
helpers hold repeated failing safe observations and permit a bounded recovery
probe; they execute no requests and override no approval, recovery or budget.
Read `references/reliability-patterns.md` for commands, limits
and the distinction between observations, permissions and verified outcomes.

For changes to this skill, compare the behavioral baseline as well as unit tests.
The CLI scenario suite is not a model-autonomy benchmark. Actual agent runs need
reviewed evidence. Reuse only scope/input/policy-bound derived analyses via the
optional cache helpers; a cache hit never replaces current verification or consent.

## Mission root and continuation

Use one runtime root: `.mission/` by default. Keep contract/state, decision log, lessons and retained metrics together there. With an explicit `--mission PATH`, use PATH for every agent-written artifact and set `NO_PROGRESS_STATE=PATH/state/call_hashes.txt` for repeat history. Open legacy `mission/` only explicitly; do not automatically move or merge existing missions.

When continuation is unclear, read `handoff` or `diagnose`: inspect missing/unverified assessments, dependency blockers, selected mission directory and installation fingerprint. Suggestions grant no permission; respect stops, denials, recovery and budgets. A reported CLI path/fingerprint identifies the installed skill, not the Nestor UI mode.

Use `handoff --compact` for a small continuation summary; request the full report when omitted steps or approval/evidence details matter. Structural indexes are report-local; re-read live evidence and authorization before work.
