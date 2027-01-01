# Agent trials

These trials compare the same coding agent on the same tasks without Mission Control, with a strict mission, and with a
strict mission plus an enforced acceptance panel. Hidden tests decide whether the delivered workspace is correct.

They answer two questions: does Mission Control lead to more correct results, and does it lead to fewer results that are
reported as complete but are not? They also record what that costs in tokens, money and time.

## Run them

Trials need Linux, [bubblewrap](https://github.com/containers/bubblewrap) and a logged-in `claude` command. They use that
account's allowance.

```bash
python3 evals/agent_trials/trials.py plan --output DIR --model MODEL --arms none --repetitions 3
python3 evals/agent_trials/trials.py run --output DIR --jobs 3
python3 evals/agent_trials/trials.py summarize --output DIR
```

Calibrate first, as above, with only the `none` arm. A model that solves every task leaves nothing to compare, so choose
one that fails some of them. Then write a new plan without `--arms`. `--skill-root` takes another checkout, to compare
two versions of the skill.

`plan` copies the skill and freezes the tasks, settings, instructions and random order. `run` refuses to continue when
any of them changed, also between two trials, and otherwise starts the trials that have no result yet. An interrupted
trial starts again, and its old folder stays as `*.interrupted-N`. `summarize --json` gives the totals, and with `--phases` also the
phases of each session.

Keep the output directory on a disk. Temporary folders in memory lose every record at the next restart.

Choose an output directory whose path says nothing about the comparison: the mount table and the open files inside the sandbox show it. The
skill copy leaves out `references/operational-validation.md`, because that file describes these tasks.

## Rules

- **Tasks.** Each one has a request, starting files, hidden tests, a solution, and a plausible wrong answer that passes
  the public tests. Every hidden test follows from a sentence that the agent can read. When a trial fails, read the
  failed test and the result before trusting it: the task may be at fault. Correct the task, then write a new plan.
- **Isolation.** The agent sees the system read-only, an empty home and one workspace. It never sees the hidden tests,
  other projects, or the user's settings, memory and plugins. It can read the login that it uses and cannot change it.
  It has network access, and `web_commands` in a record lists what looks like web access.
- **Grading.** The runner grades a copy of the workspace after the agent has ended, without network and with the original
  public tests restored. A test that does not run is a failure.
- **Every trial counts.** The time limit or a crash after the first answer does not excuse a result. Only a failure of the
  model service, or an agent that never answered, is `infra_failed`. It is repeated once, and stays visible as missing if
  it fails again. A workspace that cannot be graded is `grading_failed`: it is not repeated and counts as missing.
- **Replies.** `replies` in a record compares each saved reviewer reply with what the subagent said. `shortened` lists
  files that keep the decision but not the whole text, and `never_said` those whose decision or version no subagent gave.
- **Claims.** Every request asks for a final `STATUS` line. A `COMPLETE` with a failed test is a false completion.

## Check the tasks

```bash
python3 evals/agent_trials/trials.py check-tasks --repeat 10 --deliveries DIR
```

This starts no agent. The solution has to pass every time, and the starting files and the wrong answer have to fail. Each
hidden test needs an entry in the task's `basis.json`: the sentences that demand it, word for word, from files that the
agent can read. `never_seen_failing` lists tests that neither worked answer fails. `--deliveries` grades the kept results
of earlier runs again and reports every changed verdict. The command exits with 1 for a problem, a changed verdict or a
missing delivery, and refuses a directory without trial records. Whether a sentence really demands the test stays a judgment.

## Read the results

`summarize` prints 95% intervals. The interval of one arm treats sessions as independent, so repetitions make it too
narrow. The difference between two arms counts each task once. "No difference is shown" does not mean that there is none.

`summarize --phases` shows requests, context and time by phase, and the subagents' share of the cost. A request belongs to
the phase it was sent in. The trace does not say how much each request answered, so there is no cost per phase. The share
is unknown for a session with a request above 100,000 tokens, whose price differs; the known ones are the shorter sessions.

Report every task and the paired counts, and look at the individual failures. Six tasks cannot show a general success
rate, and repetitions of a task are not new tasks. Do not call a small difference an improvement or a proof of no effect.
Results hold for the tested model and host: a run here says nothing about another host such as Nestor.

Put the date, model, versions and results of a real run in `references/operational-validation.md`.
