# Mission guide

This guide and `templates/contract.json` are enough to draft a mission larger than one small change. Open another
reference only when a command refuses and names it. The rules for carrying the mission out are in
`references/running-missions.md`; read that after `init`, when something goes wrong or needs approval.

## Contents

- [Draft a mission](#draft-a-mission)
- [Checks and evidence](#checks-and-evidence)
- [Declare what each step touches](#declare-what-each-step-touches)

## Draft a mission

Inspect the workspace FIRST: relevant source, conventions, tests, existing artifacts and constraints. Pin one mission
directory; if it already holds a checkpoint, restore that one instead of drafting. Read lessons from similar missions
(`lessons-search` on a known store) and turn the relevant ones into criteria; recheck them against current sources.

1. Write the draft as `.mission/draft-contract.json`, inside the mission root: hosts such as Nestor refuse file tools
   outside the workspace, and `init` copies it to `contract.json`. A revision draft goes inside the current root too.
2. Fill in `request`, because a paraphrase is where a requirement changes its meaning:
   - `text`: every message of the user that demands something of the result, word for word. Leave out secrets and how to run
     the mission, such as "use this skill".
   - `sources`: documents with rules for this work, not code files. A criterion or a reading quotes each of them.
   - `quotes` of each criterion: the exact words of the text or a source that it stands for, about two whole words or more.
     The criterion must say the same as its quotes, also about failures.
   - `background`: copied sentences of `text` that ask for nothing, or only for how you work or word your final message. A
     demand marked as background is a missing criterion. Go through `text` once before `validate`: it refuses a sentence, list
     item, line that introduces a list or line of code whose words are neither in `quotes` nor here.
   - `readings`: `[{"quote": "a failed try", "reading": "the pause follows it too"}]`, your choice where the words allow two
     results that the user would notice. Repeat them in the final report.
3. Write criteria as concrete GIVEN/WHEN/THEN outcomes, with failure cases, and map each to steps. Include one that tests
   whether the combined outcome satisfies the original goal. A rule for every call or input also holds for existing code
   that the work uses: name each place, and declare its file. Keep requirements separate from tactics.
4. Decide who judges the work in `acceptance_panel`. With `enforce`, one subagent also compares the draft with the
   request before `init`; `validate` prints the command.
5. Run `validate`, which names all problems it finds at once, then `init`, which also refuses undecided template text.

Present the COMPLETE draft with its assumptions. The user reviews or amends it; do not make them co-author it through
questions, and ask only for consequential missing requirements. Step count never creates a gate, and existing
authorization permits ordinary work; controlled-mode step gates still require explicit approval. The questions in
`templates/draft-contract.md` help when the work is unfamiliar. Justify a refactor with `templates/change-necessity.md`.

Existing contracts must not be overwritten or weakened: new requirements need `revision-diff`, then `revise` into a
separate destination. Existing schema-2 missions stay compatible.

## Checks and evidence

A check is `{"manual": "..."}`, which needs an `assess` before each `verify`, or an exact argv array whose first item is its kind: `["exit0", "PROGRAM", "ARG"]`,
`["file", "PATH"]`, `["not_file", "PATH"]`, `["grep", "PATTERN", "FILE"]`, `["not_grep", "PATTERN", "FILE"]` to prove an old
call or parameter is gone, `["test", "-x", "PATH"]` or `["exec", "BASH TEXT"]`. `grep` checks read one file, never a
directory. Evidence kinds are `existence`, `content`, `behavior`, `integration`, `manual` and `source`; `source` only accepts
a web address outside the project, never a project file.

A step that writes declares `test_first`, or `test_first_exempt` with a `reason` and a `kind`: `docs`, `config`,
`exploratory`, `low_impact`, `not_reproducible` or `not_applicable`. A step with no automated check needs
`"manual_only": {"reason": "..."}`. A filled-in code step, for a Go project:

```json
{"id": "client", "description": "HTTP client with typed errors", "depends_on": ["scaffold"],
 "verify": [["exit0", "go", "test", "-v", "./..."]], "risk": "low", "needs_approval": false, "commands": [],
 "acceptance_refs": ["AC-1"], "watch": [], "retry": "safe",
 "effects": {"reads": [], "writes": ["client/client.go", "client/client_test.go"], "network": "none",
             "external_actions": [], "reversible": true},
 "test_first": {"command": ["go", "test", "-v", "./..."], "test_paths": ["client/client_test.go"]}}
```

The `test_first` command must also appear as an `exit0` check, and `test_paths` must be listed in `writes` next to at
least one file that is not a test. `verify` counts the tests that ran and fails a `test_first` command that ran none; a Go
command needs `-v` or `-json` for that. Each check has a 60-second limit. Set step `verify_timeout` for slower suites,
because two timeouts stop the mission as `no_progress`. Checks must be safe to rerun and must not start persistent
background work. `retry` is `safe` for a step that only edits files here, so a failed check needs only a correction and a new
`start`; use `inspect` when repeating the work could do harm, as with network or external actions.

When there is no live service to test against, base fixtures on official sources, such as the service's published OpenAPI
file or upstream tests, and record them with `--evidence-kind source`. Hand long research to an explore subagent with
`brief --role researcher --query TOPIC`. Any prompt you write yourself should say the same as that brief: keep commands
short, stop one that does not finish, and never search the whole filesystem with `find /`, which on WSL crawls the Windows
drive for hours. Dependency sources are in `~/.cargo/registry/src`, `~/go/pkg/mod`, `node_modules` or `site-packages`.

## Declare what each step touches

Create no project file before `start`, not even by `go mod init` or `npm init`; inspect versions read-only.
Put files that tests need to compile, such as `go.mod` or `package.json`, in a first step with `test_first_exempt`
(kind `config`), so later steps can record a real `red`.
Declare exact output paths in `effects.writes`: the files a step changes, not the whole project or build output, and
housekeeping files such as `.gitignore` in the step that creates them, or `gate` will refuse them. Name example
configuration files without a `.env` suffix, such as `env.example`: hosts such as Nestor refuse to write `*.env` files.
`network` is `none`, `self_hosted` or `external`. `watch` takes files up to 1 MiB, never directories.

Leave mission setup out of the steps: `init` refuses declared paths inside the mission directory, `validate` warns about them,
and the contract brief is not printed for such a draft. Checks should not run the controller. Keep the mission root out of git before the first commit, for example with `.mission/` in
`.git/info/exclude`: `gate` refuses a commit that carries it. Keep a push out of the steps too.

Files up to 1 MiB get SHA-256 receipts; larger files and directories get weaker metadata receipts. A directory over 50,000
entries, a FIFO or a symlink cannot be observed and needs a contract revision. Steps that change the same file make each
other's checks and reviews stale, and both must be repeated: make them one step, apart from a first step as above.

Schema 3 may declare mission-level `allowed_paths` (e.g. `["out", "build"]`): every step artifact path must then stay
inside it, also reads and watched files. Keep `["."]` unless the user limits where you may work. This validates declarations; it does not create a sandbox.
