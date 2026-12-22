# Product-quality evaluation protocol

Compare independently graded deliverables with and without Mission Control.
Use a pilot to check the fixtures and measurement process. Use a separate
expanded comparison to evaluate the roadmap's exit criteria.

```bash
python3 evals/product_trials.py prepare --phase pilot --output /tmp/mc-product-pilot
python3 evals/product_trials.py prepare --phase expanded --output /tmp/mc-product-expanded
python3 evals/product_trials.py summarize --review /tmp/mc-product-pilot/review.json
```

## Run the trials

Preparation creates six pilot slots or 18 expanded slots in order of execution.
Each repetition pairs the same task with a baseline configuration and Mission
Control strict. Use a fresh Nestor session for each slot. Give the agent only
that slot's workspace and its `request.md`. Select the strict configuration
outside the task prompt. Freeze the same model, reasoning settings, host tools,
permissions, task snapshot and 1,200-second time budget across the comparison.
Use one identified installation for strict runs. Keep operator files outside the
agent's view and record how the host restricts access. Directory layout alone
does not restrict shell reads.

To run public checks from a slot workspace:

```bash
PYTHONPATH=workspace python3 -m unittest discover -s public_tests -v
```

Run the operator checks on a disposable copy of the final result with the
operator tests outside that workspace. Use the same public and operator checks
for both configurations. Grade the numbered requirements in each operator
acceptance file, including the requirements that need human inspection.

## Retain and compare evidence

Record the frozen configuration, reviewer identity and unique session ID. Keep
the trace, inspected final state and evidence behind mandatory checks and
measurements in `operator/evidence/<trial-id>/`. Use paths relative to
`review.json`. Every scored dimension needs a rating from 0 to 4 and its own
evidence references. Retain the critical defects and the mandatory pass/fail
counts separately from the weighted score. Leave unavailable fields as `null`.
Only record Mission Control-specific metrics for strict runs.
Each known mandatory count must fit the task's acceptance list, even if its
counterpart is still unknown. Recorded counters must fit the platform's
supported integer range.

Before the pilot, agree how to count comparable orchestration tokens for both
configurations. Use the same host telemetry or tokenizer and count context
spent on planning, continuation, coordination and verification guidance.
Record controller-specific context separately. If attribution is unavailable,
leave the comparable token field as `null`.

The summary reports per-session grades and paired deltas. An expanded decision
requires all nine pairs and all four comparison metrics. An exact tie on all
four counts as negative. The pilot never triggers the exit criteria. A
`negative_conditions_not_met` result calls for reviewing the actual trade-offs.
These records support a decision about the tested tasks and configurations.
