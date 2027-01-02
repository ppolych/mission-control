# The contract review and the acceptance panel

Read this when `acceptance_panel` is `observe` or `enforce`. The hints name each command in turn.

## The contract review

A criterion is your reading of the request. If you misread a sentence, the tests and the reviewers inherit the mistake and
everything passes. So the contract keeps the user's words in `request`; `references/mission-guide.md` has its format.

`request` is optional. Every brief shows it above the criteria, and reviewers follow it where the two disagree. With
`enforce`, `init` also needs one review of the draft: `validate` prints the `brief --role contract` command. Give its prompt
to an explore subagent, save the whole reply, and pass it to `init` with `--contract-review`. After `CONTRACT: FAITHFUL`, `init` accepts this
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
votes, at the same time, and save each whole reply, verbatim, under `.mission/replies/`. Then record all of them in one call,
with `skeptic-record --content FILE` for each vote and `review-record --content FILE` for the review.

- A skeptic reply counts only by its last line, `VERDICT: NOT_REFUTED` or `VERDICT: REFUTED - <gap>`; a review only by the
  last JSON object of the form the brief asks for. `NOT_REFUTED` with a remark is unreadable, because the remark can be a
  reservation. Replace an unreadable reply with a new vote.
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
- Once the panel is satisfied, report minor findings in your final answer instead of fixing them. They need no record:
  `finding-record` is for blocking findings with `lifecycle`.

With `lifecycle: true`, a clean reply cannot close a blocker: `finding-record` records its disposition with the current
evidence digest and a passed check.

A reply is a claim: the controller cannot tell whether it came from an independent subagent.
