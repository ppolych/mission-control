# Mission guide

Read this to draft a mission larger than one small change. It holds the detail behind `SKILL.md`, whose rules still
apply. The rules for carrying the mission out are in `references/running-missions.md`; read that after `init`.

## Contents

- [Draft a mission](#draft-a-mission)
- [Declare what each step touches](#declare-what-each-step-touches)
- [Install the controller](#install-the-controller)

## Draft a mission

Inspect the workspace FIRST: relevant source, conventions, tests, existing
artifacts, and constraints. Before drafting, read lessons from similar prior
missions and the applicable `references/skill-learnings.md`.
Copy the user's request word for word into `request.text`, name the documents it relies on in `request.sources`, and quote
the exact words in each criterion: a paraphrase is where a requirement changes its meaning. State your reading where the
words allow two results. `references/subagents.md` has the format and the review of a draft before `init`.
Turn relevant lessons into observable acceptance criteria, not extra ceremony.
Use `lessons-search` on a known store for bounded, source-linked retrieval;
recheck current sources before applying history. Use optional `--diverse` for
nonredundant results and `impact`/an available LSP to locate affected code and
tests before drafting. These are candidates, not correctness evidence. Audit
contradicted/stale lessons before reuse; justify refactors with
`templates/change-necessity.md`, preserving the full goal.

Self-answer the five questions in `templates/draft-contract.md`,
then present a COMPLETE draft contract with evidence, assumptions, dependencies,
and rerunnable checks. The user reviews, approves, or amends your draft; do not
make them co-author it through step-by-step questions. Ask only for genuinely
consequential missing requirements, alongside the otherwise complete draft.
Step count never creates a gate. Existing authorization permits ordinary work;
controlled-mode step gates, described in `references/running-missions.md`, still require explicit approval.

Pin one selected mission directory and restore its checkpoint before creating
notes or acting after interruption; context refresh alone is not a reason to
resume. Draft concrete GIVEN/WHEN/THEN outcomes and map them to step/check evidence.
Use `references/execution-context.md` for mission selection,
small active-step briefs, consequence-aware decisions and combined-outcome review.

For a new mission, create a schema-3 contract from `templates/contract.json` and write the draft as
`.mission/draft-contract.json`, inside the selected mission root: hosts such as Nestor refuse file tools outside the
workspace, and `init` copies the draft to `contract.json`. Write a revision draft inside the current root too. Include a
criterion testing whether the combined outcome satisfies the original goal, or
an optional final `goal-check` step. Keep requirements separate from tactics.
Optionally declare evidence_kinds per acceptance item; the new template requires
content evidence. Use `references/quality-and-learning.md` for
behavioral baselines, sufficiency gaps, diagnosis, lesson audits and analysis cache.
Map acceptance IDs to steps; declare exact effects, watched inputs and retry
policy. The template sets `discipline: strict`: a step that writes declares
`test_first`, or `test_first_exempt` with a reason. Choose in proportion to the task
using the `references/development-method.md`; `references/strict-discipline.md`
states what is enforced, what is a heuristic and what is only an agent statement.
A strict mission stops before a push: keep the push out of the steps, then after `finish` and a passing
`goal-review` commit, run `gate --commit SHA`, and push only if it exits 0. Keep the mission root out of git before
the first commit, for example with `.mission/` in `.git/info/exclude`: `gate` refuses a commit that carries it. For drafting,
sections 4 and 5 of `references/evidence-recovery.md` explain watched inputs and declared effects.
A filled-in code step, for a Go project; checks are exact argv arrays whose first item is the check kind:

```json
{"id": "client", "description": "HTTP client with typed errors", "depends_on": ["scaffold"],
 "verify": [["exit0", "go", "test", "-v", "./..."]], "risk": "low", "needs_approval": false, "commands": [],
 "acceptance_refs": ["AC-1"], "watch": [], "retry": "inspect",
 "effects": {"reads": [], "writes": ["client/client.go", "client/client_test.go"], "network": "none",
             "external_actions": [], "reversible": true},
 "test_first": {"command": ["go", "test", "-v", "./..."], "test_paths": ["client/client_test.go"]}}
```

`network` is one of `none`, `self_hosted` or `external`. The `test_first` command must also appear as an
`exit0` check, and `test_paths` must be listed in `writes` next to at least one file that is not a test.
`watch` takes files, never directories. Name example configuration files without a `.env` suffix, such as
`env.example`: hosts such as Nestor refuse to write `*.env` files, and a declared name you cannot write
needs a whole revision.
A Go `test_first` command needs `-v` or `-json`, so `verify` counts the tests that ran; it fails a `test_first`
command that ran no tests. Use `["not_grep", "PATTERN", "path"]` to prove an old call or parameter is gone. When there is no live service to test
against, base fixtures and expected shapes on official sources, such as the service's published OpenAPI file or
upstream tests, and record them with `--evidence-kind source`. For long research, hand it to an explore subagent
with `brief --role researcher --query TOPIC` and keep only its facts; read the template again just before drafting.
Any prompt you write for a subagent should say the same as that brief: keep commands short, stop one that does not
finish, and never search the whole filesystem with `find /`, which on WSL crawls the Windows drive for hours. Look for
dependency sources where they already are: `~/.cargo/registry/src`, `~/go/pkg/mod`, `node_modules` or `site-packages`.
Decide everything before `init`: it refuses template text starting with `Replace with`. Details:
`references/subagents.md`.
For that new mission run `validate`, then `init`; existing contracts must not be overwritten or
weakened. New requirements need an explicit new mission revision (`revision-diff`, then
`revise` into a separate destination). Existing schema-2 missions stay compatible. Use helper
paths relative to this skill. Details: `references/agentic-workflow.md`
and `references/commands-lifecycle.md`.

## Declare what each step touches

Create no project file before `start`, not even by `go mod init` or `npm init`; inspect versions read-only.
Put files that tests need to compile, such as `go.mod` or `package.json`, in a first step with `test_first_exempt`
(kind `config`), so later steps can record a real `red`.
Declare housekeeping files such as `.gitignore` as writes of the step that creates them, or `gate` will refuse them.
Leave mission setup out of the steps: the contract and checkpoint belong to the controller, `init`
refuses declared paths inside the mission directory, and checks should not run the controller.
Declare the files a step changes, not the whole project or build output. When a later step makes an
earlier receipt stale, revalidate that step alone, as `evidence-recovery.md` describes.

Each check has a 60-second limit. Set step `verify_timeout` for slower suites, because two timeouts stop the mission
as `no_progress`. Checks must be safe to rerun and must not start persistent background work.

Schema 3 may declare mission-level `allowed_paths` (e.g. `["out", "build"]`): when a contract declares allowed_paths, every step artifact path must stay inside it. Omitted or `["."]` permits the whole workspace. This validates declarations, not arbitrary commands; it does not create a sandbox. See `references/commands-helpers.md`.

Declare exact output paths in `effects.writes`. Files up to 1 MiB get SHA-256 receipts; larger files
and directories get weaker metadata receipts; a directory over 50,000 entries, a FIFO or a symlink cannot be
observed and needs a contract revision. Watched inputs stay exact-hash only, so a watched file over 1 MiB refuses to start.

## Install the controller

Implementation: install the complete `scripts/` directory and root `VERSION`; the CLI requires the adjacent `mission_control/` Python package.
