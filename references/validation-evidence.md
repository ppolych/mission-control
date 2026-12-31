# Validation evidence

## Contents

- [Scope and identity](#scope-and-identity)
- [Fast and full checks](#fast-and-full-checks)
- [Expected tests](#expected-tests)
- [Finding history](#finding-history)
- [Host provenance](#host-provenance)

Use the optional schema-3 step field `validation` and the strict panel option
`lifecycle` when drafting. Existing contracts keep their original checks, receipt
rules and panel semantics. Use a separate revision to change a frozen contract.

## Scope and identity

`"validation": {}` enables exact receipts. Use the example in
`templates/validation-step.json` as a step, adapting the command and expected names.
Every opted-in step observes the whole workspace. In Git this includes tracked and
nonignored untracked files. Outside Git it includes the regular files under the
workspace. The selected mission directory is excluded. Declared reads, writes,
watches and filesystem check paths are observed even if ignored. Use regular files
and declare relevant ignored inputs explicitly. Use `env` for additional non-secret
variable names and `tools` for executable names used indirectly by a check.

The controller measures the workspace before verification and after each
check. A changed identity stops the run and enters the normal failure path.
Manual assessments bind to the identity at assessment time. If it changes before
full verification, assess the changed work again before running checks.
`validation_receipt` links the full result to the contract, step, check definitions,
workspace, file content, modes, Git HEAD and tree, controller release and engine,
executables and environment. Environment values and executable paths are hashed.
The default environment includes PATH, locale, Python settings, Go and Rust flags,
Node options and the verification timeout. Executable fingerprints use bytes and
mode, without invoking an extra command. For a program name, the controller
includes executable candidates along PATH because a missing interpreter can
cause execution to continue searching. More than 32 candidates refuse validation. Direct absolute script
interpreters are included when visible in the first 256 bytes. Include indirect
tools and configuration files that affect the outcome. Within one observation,
aliases resolving to the same executable share a fingerprint. The search order
is retained, and the next observation reads executable bytes again. The controller cannot discover every dependency.

The observation is bounded to 50,000 paths, 16 MiB per file, 128 MiB of workspace
content and 256 MiB per executable. Links, unsupported files and unreadable inputs
can refuse verification. A change and reversal between observations can escape
detection. Checks that generate files should keep disposable output outside the
observed scope. The controller does not sandbox commands or authenticate receipts.

Coverage, finish and goal review recheck the evidence. Each coverage report reads
the workspace, tools and commit once and judges every exact receipt against that
reading, so all its steps describe the same content. The panel does the same each
time it identifies the current work. A file changed while the
report runs may appear only in the next report. Verification still reads
everything again before and after each check. Use checks-only revalidation
when a later step changes the workspace. An exact receipt covers the whole workspace,
so any later change makes it stale, even a declared write of another step. By default
put `validation` only on the last step, with checks that cover the combined outcome.
Earlier steps keep their ordinary receipts for declared outputs and watched inputs.
Add it to an earlier step when that step needs fast checks, a test census or an exact
binding, and plan one revalidation of it after the later steps finish. A verification on uncommitted content
records the starting HEAD. After commit, the new HEAD can match the verified tree.
`gate --commit SHA` also compares the requested commit subtree with the receipt
using raw blob identities and Git modes. It checks the existing range, scope,
declared writes and goal review. Ignored inputs remain external to the commit.
`gate` without a commit reports mission state only. The gate does not rerun tests.

When exact validation is invalid, `coverage` lists the affected steps in
`invalid_validation` and gives reasons in `validation_issues`. A changed
binding names dimensions such as `content`, `tree`, `toolchain` or `controller`.
An unreadable observation reports `unavailable`. These diagnostics omit values.
A check that also failed retains its own exit status and error alongside
`validation_issue`. Inspect the cause before revalidating. If the controller
changed, follow the adoption rules before continuing.

Set `validation.output_digest` to an array of distinct zero-based process check
indices. Each selected result can record SHA-256 and the byte count of the
combined stdout and stderr stream. `truncated` means the stream exceeded the
512 KiB in-memory tail. The hash covers all observed bytes, including bytes
outside that tail. A timeout can leave only partial output. If capture did not
complete, the digest is null. Raw output is discarded. A digest identifies bytes
and does not prove a test passed. Use this option only for non-sensitive output.

## Fast and full checks

`validation.fast` lists zero-based automated check indices in prerequisite order.
Full verification runs them first, then all remaining checks. A failure stops the
run before the expensive checks and follows the ordinary recovery and budget rules.

```bash
python3 "$M" verify --step fix --fast
python3 "$M" verify --step fix
```

A successful fast run leaves the step active. `validation.reuse` is a subset of
`fast` containing only `file` and `not_file` checks. A matching fast receipt from
the same active attempt can satisfy those checks. All other checks run again.
Changed inputs, tools, environment or HEAD invalidate reuse. A fast result cannot
support a criterion, finish the mission or certify a commit.

## Expected tests

Use `validation.census` to map a check index to named expectations. A successful
exit and a plausible total cannot substitute for a required name. The controller
records executed, passed, failed, skipped, missing and unmet outcomes. Skipped
tests require an explicit reason in the frozen `skips` map and never count as passes.
At least one test must pass. Duplicate, incomplete, truncated or contradictory
results fail closed. Use a supported runner and stable names.

| Command | Expected name |
| --- | --- |
| `go test -json ./...` | `example.com/module::TestValue` |
| `python3 -m unittest -v test_app` | `test_app.Examples.test_value` |
| `pytest -v` | `test_app.py::test_value` |
| `cargo test` | `module::tests::value` |

Go uses structured test actions and package termination. Duplicate JSON keys
and failed builds invalidate the census. The other parsers
reconcile named results with runner totals. The controller captures a bounded
512 KiB tail and discards the raw output. Use separate checks for large suites.
Only expected names are limited to simple characters. A unittest that prints or
logs splits its result line, which `-b` prevents.
The census proves only the named outcomes the runner exposed. Unsupported
runners cannot satisfy a named census. For an uncountable test-first command
without a census, record the reason in `test_first.uncounted_reason`.

## Finding history

Add `"acceptance_panel": {"mode": "enforce", "lifecycle": true}` to a strict
contract. The reviewer may supply a stable `finding_id` and `evidence_refs`.
Without a key, the controller derives a stable identity from the title and
location without line numbers; the same title at another line of one review is
another finding. A finding with a redacted title, malformed key or unreadable
`evidence_refs` is kept, and unreadable references make the review inconclusive. `status` shows `panel.findings`, their history,
severity and current disposition. A later clean review cannot erase an open
blocker. A change in the evidence makes older decisions stale.

After inspecting the current work, take the finding ID and `evidence_digest` from
`completion_summary.acceptance_panel` in `handoff --compact`, and cite a current
passed automated check. `status` has the same digest and the full history, but
prints the whole checkpoint.

```bash
python3 "$M" finding-record --finding "$ID" --digest "$DIGEST" --disposition resolved --evidence-ref check:fix:0 --rationale "Reproduced the reported case and verified the corrected result"
```

Use `confirmed` for a finding that still holds, `false` for a mistake and `resolved`
after a correction. Resolution requires content to have changed since the latest
confirmation. Reverification alone does not count. A new review or disposition
changes the decision digest. The controller checks the evidence link. The judgment remains
a reviewer claim. A new review can reopen a finding. Enforce requires the usual
majority, a current readable review and no unresolved blocking findings. Observe
reports the same information without refusing a pass.

## Host provenance

Use `--provenance FILE` with `verify`, `criterion-review`, `goal-review`,
`review-record`, `skeptic-record` or `finding-record`. The host or adapter supplies
only the fields shown in `templates/provenance.json` and optionally the matching
command role. The controller binds the record to the applicable evidence digest.
Use `reported`, `estimated` or `unknown` for usage. Leave missing counts null.
The controller does not infer a model or independence. `metrics` exposes supplied
observations and leaves the mission-wide total null. Two separate review events
with identical host claims remain separate. The checkpoint copy of a journaled
criterion review is counted only once.

Use a separate metadata file outside the observed workspace. The controller
limits it to 4 KiB, rejects unknown keys and common credential patterns, and never
copies arbitrary host payloads. Supply only public identifiers and non-secret
session labels. Do not send credentials, prompts, reasoning or transcripts.
