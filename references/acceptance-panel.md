# The contract review and the acceptance panel

Read this when `acceptance_panel` is `observe` or `enforce`. The hints name each command in turn.

## The request and the contract review

A criterion is your reading of the request. If you misread a sentence, the tests and the reviewers inherit the mistake and
everything passes. So the contract keeps the user's words:

```json
"request": {"text": "An exception from probe counts as a failed try. ...", "sources": ["docs/firewall.md"],
            "background": ["Changing rules remotely can lock everybody out."],
            "readings": [{"quote": "a failed try", "reading": "The pause follows it as after any other failed try"}]},
"acceptance": [{"id": "AC-2", "description": "...", "quotes": ["An exception from probe counts as a failed try."]}]
```

- `text` is the user's message, copied and not summarized: every message that states a demand on the result. Leave out
  secrets and how to run the mission, such as "use this skill".
- `sources` are workspace documents with rules for this work, not code files. A criterion or a reading quotes each of them.
- `quotes` are the exact words a criterion stands for, about two whole words or more; one word only where little else is said, as in
  "Database: X". The criterion must say the same as its
  quotes, also about failures.
- `background` lists sentences that ask for nothing, or only for how you work or word your final message: a criterion for
  that message could never be met before `finish`. A demand marked as background is a missing criterion.
- `readings` state your choice where the words allow two results that the user would notice. Repeat them in the final report.

`request` is optional. With it, every brief shows the request above the criteria, and reviewers follow the request where the
two disagree. With `enforce`, `init` also needs one review of the draft:

```bash
python3 "$SKILL/scripts/mission.py" brief --role contract --contract .mission/draft-contract.json --save
python3 "$SKILL/scripts/mission.py" init --contract .mission/draft-contract.json --workspace "$PWD" \
  --contract-review .mission/replies/contract-1.txt
```

Give the printed prompt to an explore subagent and save its whole reply. After `CONTRACT: FAITHFUL`, `init` accepts this
exact draft. After `CONTRACT: DIFFERS`, correct the draft or state your reading, then run `init` with the same review. Do not
ask for a second one: a reader who is asked again finds new details each time. Before `init`, `brief --role contract` therefore
refuses a changed draft, unless the saved reply passed the earlier one or cannot be read. Save each reply before you change the draft.

## The panel

```json
"acceptance_panel": {"mode": "enforce", "skeptics": 3, "review": true}
```

`none` records that only you judge the work. With `observe`, a passing `goal-review` prints what the panel lacks; with
`enforce` it is refused until the panel is satisfied, and `gate` checks it too. `skeptics` is 1 to 5 (default 3) and `review`
defaults to true.

After `finish`, print one brief per role with `--save`, give the printed prompt to as many explore subagents as there are
votes, at the same time, and save each whole reply, verbatim, under `.mission/replies/`. Then record all of them, in one call:

```bash
python3 "$SKILL/scripts/mission.py" skeptic-record --content .mission/replies/skeptic-1.txt
python3 "$SKILL/scripts/mission.py" review-record --content .mission/replies/review-1.txt
```

- A skeptic reply counts only by its last line, `VERDICT: NOT_REFUTED` or `VERDICT: REFUTED - <gap>`; a review only by the
  JSON the brief asks for. Replace an unreadable reply with a new vote.
- The panel is satisfied when more than half of at least `skeptics` votes are `NOT_REFUTED` and the latest review has no
  finding of priority 0 or 1 at confidence 0.5 or more. An unknown priority or confidence blocks.
- A vote refutes for a demand of the request, its documents or a criterion, with a case the demand covers. Cases that nobody
  asked about are remarks. If a vote contradicts the request, keep the work and report the vote.
- Record every reply before you change the work, also one that refutes. Then fix everything the replies name in one change,
  because each change makes a new version and needs a new panel. More votes on a refuted version are refused; running the
  same checks again makes no new version.
- After three refused versions, stop and report the gaps to the user. To accept the work as it is, the user agrees to a
  revision with mode `none`.
- A late objection can still overturn a passing majority. If the panel is no longer satisfied, the passing goal review is
  archived and a new one is needed.
- Once the panel is satisfied, report minor findings instead of fixing them.

With `lifecycle: true`, a clean reply cannot close a blocker: `finding-record` records its disposition with the current
evidence digest and a passed check.

A reply is a claim: the controller cannot tell whether it came from an independent subagent.
