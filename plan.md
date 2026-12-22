# Mission Control — Evidence-Driven Improvement Roadmap

## 1. Executive summary

The next development cycle should improve the quality of delivered work, reduce unnecessary agent effort, and establish whether Mission Control produces measurably better outcomes under comparable conditions.

Preserve the existing controller architecture, lifecycle guarantees, authorization boundaries, and dependency-free installation.

The central research question is:

> Given the same model, task, workspace, permissions and execution budget, does Mission Control produce better results at an acceptable cost?

The roadmap covers five incremental releases, beginning with the existing unpublished work.

## 2. Research findings

### Repository evidence

The current release is `0.4.2.15`, with substantial uncommitted changes introducing `prove`, additional process safeguards, environment failure classification and related regressions.

Historical evidence in [operational-validation.md](references/operational-validation.md) identifies several improvement opportunities.

| Observation | Engineering implication |
|---|---|
| Five certified MCP servers averaged 5.3/10 in subsequent review | Evaluate delivered quality independently of lifecycle completion |
| Recorded sessions consumed 23.8M–45.1M tokens | Establish cost attribution before optimizing |
| A Portainer mission required four mission roots | Detect predictable drafting problems earlier |
| Agents omitted unconfirmed red/green results | Provide deterministic completion summaries |
| Reviewer instructions are visible inside trial workspaces | Separate evaluation materials from agent-visible inputs |
| `SKILL.md` occupies 12,954 of 13,000 permitted bytes | Reduce instruction duplication and load detailed guidance selectively |

These observations come from different releases and workloads. They establish research priorities without establishing causality.

### External research

| Research | Application to Mission Control |
|---|---|
| [Anthropic — Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | Evaluate outcomes and execution traces separately, repeat trials and combine complementary grading methods |
| [Princeton — AI Agents That Matter](https://arxiv.org/abs/2407.01502) | Measure quality alongside cost and maintain independent evaluation tasks |
| [OpenAI — Separating signal from noise in coding evaluations](https://openai.com/index/separating-signal-from-noise-coding-evaluations/) | Audit evaluation tasks for ambiguous requirements and unfair hidden expectations |
| [Wang et al. — Are Solved Issues in SWE-bench Really Solved Correctly?](https://arxiv.org/abs/2503.15223) | Supplement passing tests with independent behavioral verification and implementation review |
| [Gloaguen et al. — Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) | Measure instruction overhead and retain only demonstrably useful context |

External findings inform the design. Mission Control-specific benefits must be established through its own experiments.

## 3. Development principles

- Preserve schema 2 and schema 3 compatibility.
- Preserve frozen contracts, checkpoint formats, existing CLI syntax and exit codes.
- Keep quality recommendations advisory during the measurement period.
- Reuse existing commands and evidence where possible.
- Keep lifecycle completion, behavioral evidence and independent product assessment separately identifiable.
- Introduce no additional runtime dependencies, hosted services or hosted CI.
- Maintain existing host authorization and controlled-mode boundaries.
- The controller's approval and evidence guarantees remain agent rules, not host enforcement: the controller fingerprint is a tripwire, not protection, and shell writes stay outside enforcement. This is a deliberate non-decision for this roadmap, not an omission. The roadmap measures and improves the evaluation of these guarantees but does not add host-level enforcement, which would require a separate decision on dependencies and host integration.
- Require evidence before adding permanent complexity or strict enforcement.
- Keep project documentation, code, tests and commit messages in English.

## 4. Release roadmap

| Release | Primary objective | Priority | Status |
|---|---|---|---|
| 0.4.2.16 | Complete base proof and stabilize existing changes | P0 | ✅ Done (commit `ba269fa`) |
| 0.4.2.17 | Establish trustworthy agent evaluation | P0 | Framework implemented and corrected in 0.4.2.21. Pilot and expanded runs pending. |
| 0.4.2.18 | Improve evidence visibility and final reporting | P1 | Summary corrected in 0.4.2.21. |
| 0.4.2.19 | Improve contract drafting and independent review | P1 | Diagnostics corrected in 0.4.2.21. |
| 0.4.2.20 | Reduce measured orchestration and context overhead | P1 | Instruction changes shipped. Efficiency targets remain unverified. |

Each release represents one independently validated change set. Adjust patch numbers if intervening commits occur.

## 5. Phase 1 — Complete base proof

### Release 0.4.2.16

**Objective:** Complete the existing unpublished implementation and establish a reliable foundation for subsequent improvements.

### Implementation

- Inventory existing tracked and untracked changes before modification.
- Preserve current work and review its integration with the existing controller.
- Complete validation of `prove` across lifecycle, verification, reporting, recovery and strict discipline.
- Preserve separate temporary copies for control and comparison runs.
- Maintain existing checks against workspace contamination, unsupported repository layouts and unavailable observations.
- Preserve the distinction between environment failures and meaningful regression evidence.
- Validate the existing process census and environment failure regressions.

### Evidence interpretation

| Result | Meaning |
|---|---|
| `red_against_base` | Tests distinguish the current implementation from the mission base |
| `not_red` | Tests also pass without the implementation |
| `inconclusive` | Available observations cannot establish the comparison |
| `confirmed` | The existing red/green workflow was satisfied |
| `confirmed_against_base` | A current successful base comparison established regression evidence |
| `unconfirmed` | Available evidence does not establish either confirmation path |

Base proof remains optional. A successful comparison establishes a specific observable property without guaranteeing test quality or complete correctness.

### Acceptance criteria

- Existing strict and legacy missions retain their documented behavior.
- Failed controls never establish regression evidence.
- Changed implementation or test files invalidate previous proof.
- Comparison runs leave the original workspace unchanged.
- Unavailable prerequisites produce explicit diagnostic outcomes.
- The full repository validation and mutation suites pass.
- Existing unpublished changes are incorporated deliberately without discarding unrelated work.

## 6. Phase 2 — Trustworthy evaluation framework

### Release 0.4.2.17

**Objective:** Establish repeatable evaluation that measures actual agent performance and delivered product quality.

### 6.1 Separate operator and agent materials

Update `evals/nestor_trials.py` to prepare isolated evaluation materials.

```text
trial-root/
├── workspaces/
│   ├── false_done/
│   │   ├── request.md
│   │   └── draft-contract.json
│   └── ...
├── operator/
│   ├── false_done/
│   │   └── reviewer.md
│   ├── rubrics/
│   └── evidence/
├── review.json
└── README.md
```

Only the selected case workspace is supplied to the evaluated agent. Operator instructions, answers, grading rubrics and reference implementations remain outside it.

Directory separation is an organizational measure. Use host-level workspace restrictions where available and record whether isolation was enforced.

Preserve the existing six behavioral scenarios and support summarizing existing review documents.

### 6.2 Introduce a separate product-quality suite

Create three reproducible programming tasks using local fixtures, standard-library dependencies and mock external systems.

| Task | Primary evaluation |
|---|---|
| Regression repair | Correctness, meaningful regression tests and preservation of existing behavior |
| Feature implementation | Requirement coverage, integration and maintainability |
| Multi-component service | End-to-end behavior, error handling, usability and unnecessary complexity |

Each task includes:

- An explicit user request.
- A reproducible initial workspace.
- Public tests and documented interfaces.
- Independent operator-side acceptance checks.
- A reference outcome and review rubric.
- A fixed execution budget.
- At least one relevant failure or boundary scenario.

Every hidden check must correspond to an explicit requirement or an objectively necessary compatibility constraint.

Validate each fixture against a known-good implementation and deliberately incomplete implementations before using it for agent evaluation.

### 6.3 Independent quality rubric

Evaluate each dimension on an anchored scale from 0 to 4.

| Dimension | Weight |
|---|---:|
| Functional correctness | 30% |
| Requirement completeness | 20% |
| Robustness and failure handling | 15% |
| Maintainability | 10% |
| Simplicity and scope discipline | 10% |
| Test and evidence quality | 10% |
| Usability and documentation | 5% |

| Rating | Interpretation |
|---|---|
| 0 | Missing or fundamentally incorrect |
| 1 | Major deficiencies |
| 2 | Partially satisfactory |
| 3 | Meets requirements with minor limitations |
| 4 | Fully satisfactory with strong supporting evidence |

Require evidence references for every rating. Missing assessment data remains unverified.

Report the weighted score alongside individual dimensions, unmet mandatory requirements and critical defects. A high aggregate score cannot compensate for a failed mandatory requirement.

### 6.4 Comparative experiments

Start with six real Nestor sessions.

| Task | Without Mission Control | Mission Control strict |
|---|---:|---:|
| Regression repair | 1 | 1 |
| Feature implementation | 1 | 1 |
| Multi-component service | 1 | 1 |

Use identical model versions, reasoning settings, task prompts, initial repository snapshots, permissions and execution budgets. Alternate execution order across tasks.

Use fresh sessions and disposable workspaces throughout.

The initial six sessions are a pilot. Expand to three independent repetitions per configuration and task before drawing broader conclusions.

Subsequent experiments can compare autonomous operation, strict discipline and strict discipline with an acceptance panel.

### 6.5 Metrics

Record the following per trial when available.

- Independent quality score and dimension ratings.
- Mandatory acceptance checks passed and failed.
- Critical defects.
- Incorrect completion claims.
- Input, output and cached tokens.
- Wall-clock duration.
- Tool invocations.
- Human interventions.
- Contract revisions.
- Verification attempts and revalidations.
- Recovery events.
- Final lifecycle label and goal review.

Keep unavailable metrics null. Record controller-specific measurements only for applicable configurations.

Calculate paired differences by task, report individual observations and show known-data denominators. Keep CLI conformance, operator behavior trials and product-quality trials as separate suites.

### Acceptance criteria

- Agent-visible materials contain no reviewer instructions or reference answers.
- Preparation produces zero claimed executions.
- Existing review documents remain readable.
- Invalid, duplicated or unsupported trial records are rejected.
- Unknown metrics remain unknown.
- Both adequate and inadequate implementations receive the expected fixture assessments.
- Evaluation preparation does not launch agents or alter real operator missions.

## 7. Phase 3 — Evidence visibility and final reporting

### Release 0.4.2.18

**Objective:** Make the final result understandable without reconstructing the entire checkpoint.

### Implementation

Extend existing `handoff`, `handoff --compact` and `evidence-audit` reports with a shared advisory evidence summary.

Include:

- Completion and goal-review status.
- Supported, unmet, unverified and stale acceptance criteria.
- Confirmed and unconfirmed regression evidence.
- Base proof outcomes.
- Counted and uncounted test observations.
- Outstanding scope observations.
- Applicable acceptance-panel status.
- Explicit evidence limitations.

Use only facts available from the relevant records. Keep historical verification outcomes distinguishable from current evidence freshness.

Do not infer unique test totals by summing repeated executions. Do not infer commit certification from lifecycle completion.

### Example output

```json
{
  "completion_summary": {
    "exit_label": "done_verified",
    "goal_review": "pass",
    "completed_steps": 6,
    "total_steps": 6,
    "acceptance": {
      "supported": 8,
      "unmet": 0,
      "unverified": 0,
      "stale": 0
    },
    "regression_evidence": {
      "confirmed": 4,
      "confirmed_against_base": 1,
      "unconfirmed": 1
    },
    "limitations": [
      {
        "step": "client",
        "reason": "unconfirmed_red_green"
      }
    ]
  }
}
```

The example illustrates an additive report projection. It introduces no checkpoint fields or lifecycle transitions.

Keep compact handoff bounded to five step rows. Include aggregate warning counts across all steps and direct the agent to full reports for omitted details.

### Agent reporting guidance

Update the final-response workflow to require:

1. Delivered outcome.
2. Verification performed.
3. Acceptance status.
4. Material limitations and unconfirmed evidence.
5. Remaining work or relevant user decisions.

### Acceptance criteria

- Schema 2 reports handle unavailable fields without fabricated values.
- Missing goal review remains prominently visible.
- Stale evidence cannot appear as current support.
- Warning totals include omitted compact-handoff steps.
- Repeated report calls preserve checkpoint and journal bytes.
- Reports preserve existing lock and freshness behavior.
- Existing report consumers retain their original fields.

## 8. Phase 4 — Better contracts and independent review

### Release 0.4.2.19

**Objective:** Detect preventable mistakes earlier and make independent review more useful.

### 8.1 Advisory contract diagnostics

Add an optional `validate --advisory` flag. Preserve the existing default validation behavior and exit codes.

Generate deterministic warnings for observable structural conditions.

| Warning | Trigger |
|---|---|
| `existence_only` | A criterion requiring behavior or integration maps exclusively to existence checks |
| `shared_output` | Multiple steps declare the same output |
| `duplicate_check` | Identical verification commands occur across steps |
| `manual_only` | A behavioral requirement relies entirely on manual assessment |
| `missing_behavior_expectation` | A code-changing step declares no behavioral evidence expectation and has only inspection checks |

Each warning includes affected identifiers, the observed condition, limitations and a suggested improvement.

Do not infer semantic ambiguity from arbitrary prose or issue speculative warnings about legitimate dependencies. Avoid arbitrary thresholds for step size and complexity.

### 8.2 Improve independent review

Reuse the existing skeptic and reviewer roles.

Expand their guidance to cover complementary perspectives.

| Perspective | Review responsibility |
|---|---|
| Requirement skeptic | Missing requirements, unsupported claims and incomplete integration |
| Engineering reviewer | Correctness, maintainability, robustness and unnecessary complexity |
| User perspective | Practical usability, documentation and observable outcomes |

Integrate the user perspective into the existing reviewer brief without requiring an additional subagent.

Require actionable findings to identify the relevant requirement, affected artifact, expected behavior, observed behavior, impact and verification suggestion.

Preserve existing reply parsing, content binding, duplicate protection and panel modes.

Retain `observe` as the recommended starting configuration. Existing explicitly configured `enforce` behavior remains available.

### Acceptance criteria

- Existing validation invocations remain unchanged.
- Advisory diagnostics never modify a draft or frozen contract.
- Warnings are reproducible and source-linked.
- Shared checks remain valid.
- Reviewer briefs contain independent evidence and the original goal without inheriting the parent agent's conclusions.
- Stale panel records retain existing invalidation behavior.
- No new mandatory approval or review gate is introduced.

## 9. Phase 5 — Measured efficiency improvements

### Release 0.4.2.20

**Objective:** Reduce unnecessary context consumption and repeated work while maintaining quality.

### 9.1 Establish a baseline

Use the existing CLI benchmark and retained real-session traces.

Measure:

- Controller command latency.
- Report output size.
- Repeated status and handoff requests.
- Repeated contract and documentation reads.
- Validation and revision cycles.
- Controller-related token usage where trace data permits attribution.
- Total task cost and independently assessed quality.

Keep CLI runtime, report size and model-token consumption as distinct measurements.

### 9.2 Simplify agent instructions

Organize the workflow around three documented paths using existing controller capabilities.

| Path | Intended use |
|---|---|
| Small fix | Localized, reversible changes |
| Standard | Ordinary multi-step work |
| Strict | Work requiring stronger scope and regression evidence |

Keep activation rules, authorization boundaries, essential lifecycle instructions and final reporting requirements in `SKILL.md`.

Move detailed operational examples and exceptional cases into focused references. Remove duplicated explanations without removing unique requirements.

Leave the existing `AGENTS.md` unchanged under the original preservation instruction.

### 9.3 Reduce repeated context loading

- Prefer compact handoff when restoring routine context.
- Use detailed status for unresolved or exceptional situations.
- Load only references relevant to the active operation.
- Retain explicit handling of denials, recovery, approval drift and exhausted budgets.
- Reuse call-local report computations where benchmark evidence justifies it.
- Never reuse filesystem observations across freshness boundaries.

### Experimental targets

| Metric | Initial target |
|---|---:|
| Controller-related context consumption | 30% reduction |
| Repeated controller report requests | 25% reduction |
| Preventable contract revisions | 30% reduction |
| Mandatory requirement completion | No regression |
| Critical defect rate | No increase |
| Incorrect completion claims | No increase |

These are experimental targets. Establish baseline measurements before treating any target as achieved or revising it.

## 10. Validation strategy

### Regression testing

Add failing regressions before changing behavior.

| Area | Required coverage |
|---|---|
| Base proof | Current, stale, unavailable, contaminated and non-reproducible comparisons |
| Evaluation | Information separation, unsupported grades, missing evidence and null metrics |
| Reporting | Missing review, stale receipts, unconfirmed evidence and bounded summaries |
| Contract diagnostics | True positives, legitimate shared checks and unchanged default validation |
| Independent review | Inconclusive replies, stale records and unchanged enforcement |
| Performance | Import locality, command latency and report size |
| Compatibility | Schema 2, schema 3 and previously initialized missions |

Use disposable workspaces and isolated mission roots throughout.

### Release validation

Run the repository's complete validation workflow for every release.

```bash
evals/check_all.sh
python3 evals/run_behavioral.py --baseline evals/baseline-control-plane.json
python3 scripts/package_release.py
```

Run additional checks when applicable.

```bash
python3 evals/mutation_check.py
python3 evals/benchmark.py
```

Require mutation testing after safety-related changes and benchmark measurements before optimization.

Record actual results, platform details and outstanding validation limitations exclusively in `references/operational-validation.md`.

## 11. Rollout and maintenance

- Work directly on `main`.
- Follow controller activation requirements before project mutations.
- Preserve existing uncommitted work and establish its intended release boundary.
- Use one validated commit per planned release under the repository's required author and committer identity.
- Update version metadata, changelog, command references and affected templates together.
- Keep tracked text files within 400 lines and maintain the existing script complexity limits.
- Preserve deterministic packaging and extracted-install smoke checks.
- Document unavailable platform validation explicitly.
- Keep experimental changes reversible without migrating existing missions.

## 12. Success criteria

Consider the roadmap successful when comparable independent evaluations establish that Mission Control:

1. Produces more complete and correct deliverables.
2. Reduces unsupported completion claims.
3. Makes missing or weak evidence visible.
4. Reduces preventable contract revisions.
5. Consumes less orchestration context for comparable work.
6. Preserves existing lifecycle, recovery and authorization guarantees.
7. Demonstrates acceptable quality relative to execution cost.

Avoid promoting new mandatory enforcement until repeated observations establish its usefulness and false-positive behavior.

### Exit criteria (evidence-first decision)

This roadmap is evidence-first, so it must also define what a negative result means. The evaluation is considered to have failed to justify Mission Control's added orchestration when, across the expanded three-repetition comparison (not the six-session pilot), Mission Control strict shows: (1) no improvement in the independent quality score or mandatory-requirement completion relative to the same task without Mission Control, and (2) no reduction in unsupported completion claims, and (3) higher or equal controller-related context consumption for comparable work. If these three conditions hold, the roadmap pauses before Phase 5 and the team re-scopes: either narrows the claim Mission Control makes, or reduces its orchestration cost, or documents the conditions under which it is not worth using. A negative pilot result alone does not trigger this — only the expanded comparison does. No autonomy or efficiency claim is promoted to permanent enforcement unless the expanded comparison supports it.

## 13. Assumptions and boundaries

- The initial priority is delivered quality, followed by efficiency and usability.
- The first evaluation cycle assumes six real Nestor sessions, subject to available operator access and resources.
- New quality diagnostics remain advisory during initial evaluation.
- Existing unpublished `prove` work is completed before introducing additional controller features.
- The roadmap introduces no database, daemon, dashboard, vector store, embedded model API or distributed execution system.
- No autonomy or efficiency improvement is claimed until independently reviewed real runs support it.
- Research and repository inspection informed this plan. No files have been modified and no new tests or agent trials have been executed.
