# Subagents, the acceptance panel and counted tests

Read this when a mission uses subagents, declares `acceptance_panel`, or a check refuses because tests were
not counted. It holds the detail behind `SKILL.md`, whose rules still apply.

## Contents

- [Subagents in Nestor](#subagents-in-nestor)
- [Briefs](#briefs)
- [The request and the contract review](#the-request-and-the-contract-review)
- [The acceptance panel](#the-acceptance-panel)
- [Counted tests](#counted-tests)
- [More checks and evidence](#more-checks-and-evidence)
- [Controller identity](#controller-identity)
- [What these records prove](#what-these-records-prove)

## Subagents in Nestor

Nestor's `subagent` tool takes `type`, `description` and `prompt`. An `explore` subagent (the default) has read-only
tools: read, grep, list_dir, read-only bash and web search. A `general` subagent can also write, edit and run bash, needs
Agent mode, and runs one at a time unless `at_once` is set. A subagent sees nothing of your conversation and cannot ask
questions, so its prompt must carry everything it needs. Only its final answer comes back to you.

Rules for a mission:

- Only you run `mission.py` commands that change state. A subagent may run read-only ones such as `status` or `coverage`.
- Run at most one `general` subagent at a time, and only for the active step: the mission has one active step.
- Give a subagent a `brief`, not your own conclusions. A reviewer told what you believe tends to agree with it.
- Use an `explore` subagent for long research. Your context then grows by its findings, not by everything it read,
  and a command that hangs stops only that subagent.

## Briefs

`brief --role ROLE` prints a complete prompt and changes no mission state. Add `--save` to keep it in `briefs/` under the
mission directory and print a short prompt that names the file. Give the short prompt to the subagent: you then neither
read nor repeat up to 60 KiB of work for every voter.

| Role | Use | Extra flags |
| --- | --- | --- |
| `researcher` | Facts from official documentation, specifications and upstream source, each with its source | `--query TOPIC` |
| `tester` | Tests for a step written from its criteria and sources, without opening its implementation | `--step ID` |
| `skeptic` | One vote: does the work satisfy every criterion? | none |
| `reviewer` | Bugs introduced by the work, by priority, as JSON | none |
| `contract` | Compares a draft with the user's request, before `init` | `--contract FILE` |
| `worker` | The active step, for a `general` subagent, with its limits, the work so far and the checks that failed last | `--step ID` |

The skeptic and reviewer briefs include the git diff since the mission began and the content of declared files that git
does not track yet, up to 60 KiB, and name the files they left out. Give each brief to its own subagent: separate
subagents vote independently, and Nestor runs subagents started together at the same time.

A step that you can finish in a few edits is cheaper to do yourself. Use a worker for a long step, or after an attempt
that filled your context. Its last line says what comes next, and only `verify` completes the step:

| Last line | What to do |
| --- | --- |
| `RESULT: DONE` | Read the change, then `verify`. |
| `RESULT: PARTIAL - ...` | Continue yourself or print a new worker brief, which shows the work so far. |
| `RESULT: BLOCKED - information ...` | Find the fact, with a researcher if needed, then print a new brief and add the fact. |
| `RESULT: BLOCKED - scope ...` | Propose a `revise` to the user. Never widen the step in the prompt. |
| `RESULT: BLOCKED - environment ...` | Report what is missing. |
| anything else | Treat the work as unfinished. After two such replies, do the step yourself. |

## The request and the contract review

A criterion is your reading of the request. If you misread a sentence, the tests and the reviewers inherit the mistake and
everything passes. So keep the user's words in the contract:

```json
"request": {"text": "An exception from probe counts as a failed try. ...", "sources": ["docs/firewall.md"],
            "background": ["Changing rules remotely can lock everybody out."],
            "readings": [{"quote": "a failed try", "reading": "The pause follows it as after any other failed try"}]},
"acceptance": [{"id": "AC-2", "description": "...", "quotes": ["An exception from probe counts as a failed try."]}]
```

- `text` is the user's message, copied and not summarized. Leave out secrets. With several messages, copy each one that
  states a demand on the result. Leave out how to run the mission, such as "use this skill".
- `sources` are workspace documents with rules for this work, not code files. A quote may come from them.
- `quotes` are the exact words a criterion stands for, whole words, about two of them or more. Drafting refuses a quote that
  is in neither place; line breaks do not matter. Write the criterion so that it says the same as its quotes, also about failures.
- `background` lists sentences of the request that ask for nothing, or only for how you work or word your final message: a
  criterion for that message could never be met before `finish`. Drafting refuses a sentence that no criterion, reading or
  background entry touches, and a source that nothing quotes. A demand marked as background is a missing criterion.
- `readings` state your choice where the words allow two results that the user would notice. Repeat them in the final report.

`request` is optional, and a contract without it behaves as before. With it, all briefs show the request above the criteria,
and reviewers follow the request where the two disagree. With an enforced panel, `init` also needs a review of the draft:

```bash
python3 "$SKILL/scripts/mission.py" brief --role contract --contract .mission/draft-contract.json --save
python3 "$SKILL/scripts/mission.py" init --contract .mission/draft-contract.json --workspace "$PWD" \
  --contract-review .mission/replies/contract-1.txt
```

Give the printed prompt to an explore subagent and save its whole reply. After `CONTRACT: FAITHFUL`,
`init` accepts this exact draft. After `CONTRACT: DIFFERS`, correct the draft or state your reading, then run `init` with the
same review; `validate` says so too. Do not ask for a second one: a reader who is asked again finds new details each time. Without an enforced panel the review
is optional, and worth one subagent when a misreading would be costly.

## The acceptance panel

A strict contract may declare:

```json
"acceptance_panel": {"mode": "observe", "skeptics": 3, "review": true}
```

The templates leave `mode` open and `init` refuses it undecided. `{"mode": "none"}` records that only you judge the work.

`skeptics` is 1 to 5 (default 3) and `review` defaults to true. After every step is complete, save each subagent's
whole reply, verbatim and not summarized, under `.mission/replies/`, and record it. The mission root is outside the scope
check, so these files never count as undeclared changes; a reply saved elsewhere in the workspace would.

```bash
python3 "$SKILL/scripts/mission.py" skeptic-record --content .mission/replies/skeptic-1.txt
python3 "$SKILL/scripts/mission.py" review-record --content .mission/replies/review-1.txt
```

The controller reads the reply itself. A skeptic reply counts only by its last line, `VERDICT: NOT_REFUTED` or
`VERDICT: REFUTED - <gap>`; any other reply is inconclusive and never counts as passing. A review reply must hold the JSON
the brief asks for; otherwise it is inconclusive.

The panel is satisfied when the current work has at least `skeptics` votes, more than half of them `NOT_REFUTED`, and,
with `review`, a readable latest review with no finding of priority 0 or 1 at confidence 0.5 or more. A finding with an
unknown priority or confidence counts as blocking. Each record is bound to the content of all declared writes, so any
change after a vote makes it stale: fix what a refuting vote names, then ask again.

A brief names the version of the work it shows, and the reply repeats it. Running the same checks again is no new version. A reply about another version is refused, so a
change made while subagents were reading cannot collect their votes. A reply that leaves the name out still counts, with
`work_named: false`.

A majority that refutes is final for that version, and more votes on it are refused. A majority that does not refute can
still be overturned by later objections. Replace an unreadable reply with a new vote. The brief for the next reviewer
lists the blocking findings of the earlier version, and skeptics do not see them. After three refused versions the
advice is to stop and report the gaps to the user. Record every reply before you change the work, also one that refutes it:
rounds that are not recorded hide this limit, and `brief --save` warns about them.

A vote refutes for a demand of the request, its documents or a criterion, with a case the demand covers. Cases that nobody
asked about are remarks. Once the panel is satisfied, report minor findings instead of fixing them, because any change needs
a new panel. If a vote contradicts the request, keep the work and report the vote.

In `observe` mode, `goal-review --verdict pass` still succeeds and prints what the panel lacks. In `enforce` mode it is
refused until the panel is satisfied. Start with `observe`, and use `enforce` once refusals have proved accurate.
If a later vote or review leaves an enforced panel unsatisfied, the controller archives the passing goal review.
Resolve the findings and record a new passing goal review. `gate` checks the current panel even on older checkpoints.

With `acceptance_panel.lifecycle: true`, use stable finding IDs and current check references. A clean reply cannot
close a blocker. Use `finding-record` with the current evidence digest and a passed check to record its disposition.

## Counted tests

A passing test command proves nothing if it ran no tests: `go test ./...` exits 0 with `[no test files]`, and a `-run`
or `-k` filter that matches nothing also passes. Verify therefore grades every check of a schema-3 mission:

- `inspection`: file, grep and similar checks show that something exists.
- `build_only`: it built or type-checked; for a test runner, it ran zero tests.
- `assertions_executed`: a test runner ran tests; the count is recorded.
- `unknown`: a test runner's summary could not be read. It never satisfies a `test_first` command.

The argv decides the tier and the output only refines it, so a `cat` or `echo` of a runner's summary never counts as
tests. Recognized runners: `go test`, `cargo test`, `pytest` and `python -m pytest`, `python -m unittest`, `npm`/`pnpm`/
`yarn`/`bun test`, `node --test`, `jest`, `vitest`, `mocha`, `cargo nextest`, `mvn test` and `dotnet test`. Each runner's
own summary is read, and another runner's summary line in the output is ignored. `npm test` and similar run a script the
project chose, so any JavaScript runner's summary is read there. Go counts tests with `-v` or `-json`; a `test_first`
command must use one of them. `go test -list`, `-c` and `-run '^$'` run no tests and grade `build_only`.
For counted Go tests, a package summary alone leaves the count unknown. A suite with only skipped tests grades
`build_only`. Disabled flags such as `-v=false` and `-json=false` do not satisfy the draft requirement.

In a strict mission whose `status` records a `controller`, the `test_first` command of each step must reach
`assertions_executed`, or verify fails with the reason. Drafting refuses a `test_first` command that is not a recognized
runner, unless `test_first.uncounted_reason` explains why its tests cannot be counted; `finish` and `goal-review` then
print which steps were not counted, for the final report.

## More checks and evidence

- `["not_grep", "PATTERN", "path"]` passes when the pattern is absent, for a change that must leave no old call or
  parameter behind. A missing file is an error, never a pass.
- `--evidence-kind source` with `--evidence-ref source:https://…` records where an API fact comes from, such as an
  OpenAPI file or an upstream test. Use it with fixtures copied from that source, not with mocks written from memory.
- `init` and `revise` refuse a strict contract that still holds template text starting with `Replace with`.

## Controller identity

`init` records the controller's version and a fingerprint of its code. If the code changes during the mission, commands
that change state refuse. Never edit the skill to get past a refusal: report the refusal to the user. When the user
upgraded the skill on purpose, `controller-adopt --rationale TEXT` records who changed it and why, and work continues.

## What these records prove

The controller cannot tell whether a reply came from an independent subagent, whether a test was written without
reading the implementation, or whether a source says what the rationale claims. It records these as claims, as it
records criterion reviews. The controller fingerprint is a tripwire, not protection: whoever can edit the controller
can edit the check. Counted tests prove that tests ran and passed, not that they test the right thing.
