# Release validation history

## Contents
- [Review of 0.4.3, 2027-01-02, same version](#review-of-043-2027-01-02-same-version)
- [Release 0.4.3 verification, 2027-01-01](#release-043-verification-2027-01-01)
- [Reliability patterns — same version, 2026-10-31](#reliability-patterns--same-version-2026-10-31)
- [0.3.2 — quality, evidence and learning](#032--quality-evidence-and-learning)
- [0.3.2 — five-pass corrective review, unchanged release](#032--five-pass-corrective-review-unchanged-release)
- [Post-split five-pass audit (unchanged 0.3.2)](#post-split-five-pass-audit-unchanged-032)
- [Optional allowed_paths at unchanged 0.3.2](#optional-allowed_paths-at-unchanged-032)
- [Five-pass containment compatibility review (unchanged 0.3.2)](#five-pass-containment-compatibility-review-unchanged-032)
- [Release validation](#release-validation)
- [Release 0.4.2.20 baseline (pre-optimization)](#release-04220-baseline-pre-optimization)
- [Release 0.4.2.20 verification](#release-04220-verification)
- [Release 0.3.3 verification](#release-033-verification)
- [Earlier baseline records moved from AGENTS.md](#earlier-baseline-records-moved-from-agentsmd)
- [Six optimizations at unchanged 0.3.3](#six-optimizations-at-unchanged-033)
- [Agent-usability review at unchanged 0.3.3](#agent-usability-review-at-unchanged-033)
- [Performance measurement](#performance-measurement)
Initial operational run: 2026-10-31, release **0.3.1**. Later release records
are appended below; current release is **0.4.3**.
Test counts are the number `unittest` reports (`Ran N tests`), which equals
`unittest.defaultTestLoader.discover('tests').countTestCases()`. A text count of
`def test_` is lower, because test classes inherit test methods from shared fixtures.
No contract schema, default mode, approval, recovery or attempt-budget policy
was changed. The additions are `metrics`, `handoff`, bounded `lessons-search`,
and prompt guidance for progress/waits, safe polling and evidence-based review.
The metrics example was corrected from an accidental schema-3 contract to an
export event.
Actual validation:
- Full suite: **165 tests passed**, comprising the previous 154-test baseline
  and 11 operational-helper regressions.
- Skill frontmatter validation passed.
- Schema-3 contract template validation passed.
- Bash syntax and ShellCheck passed.
- JSON templates parse; local Markdown links resolve.
- A disposable combined-flow smoke test passed: initialization, start, manual
  assessment, verification, supported acceptance review, finish, passing goal
  review, metrics, handoff and lesson search. Exports left checkpoint bytes unchanged.
New regressions cover the corrected template, deterministic read-only metrics,
unknown schema-2 history, active and pending-approval handoffs, preserved digests,
bounded/paginated selective search, symlink/FIFO/oversized-file exclusion,
invalid queries, corrupt journal refusal, missing mission refusal and legacy
empty optional journal compatibility.
Limitations: token usage and human interventions are unknown without host data;
metrics exports require explicit retention/deduplication; handoffs do not prove
live approval/workspace identity. Lesson scans are bounded historical context.
Polling/retry classifications and review quality are agent guidance, not an
external process monitor, permission system or measured autonomy benchmark.

## Review of 0.4.3, 2027-01-02, same version

`evals/check_all.sh` passed on WSL2: 1302 tests in each of two passes, the second with a symlinked `TMPDIR`. All 248 mutants were caught, 15 of them new. Four reviews reproduced their findings as scripts; the scripts were run again after the fixes. In 244 saved skeptic replies and briefs no `NOT_REFUTED` line had a remark, so the stricter reading loses none of those votes. pytest, jest, vitest, mocha, bun, Maven and .NET are not installed here, so their summaries were tested as text only. No agent session and no macOS run was performed.

## Release 0.4.3 verification, 2027-01-01

`evals/check_all.sh` passed on WSL2: 1254 tests in each of two passes, the second with a symlinked `TMPDIR`. All 233 mutants were caught.

Two further independent reviews of the changes since 0.4.2.29 reproduced 16 defects, and all were fixed. Two of them had recorded a false red: a runner that ran no tests, and a declared test that git ignores. One reviewer followed the hints of about 3,400 random missions and continued about 1,100 missions begun under seven older releases, without a crash or a checkpoint changed by a refusal. Median command times equal those of 0.4.2.29, about 70 ms. No macOS run was performed.

In a scripted three-step mission with an enforced panel, the commands print about 8.6 KB in all, without `status`. The documents such a mission needs are about 25 KB. `--help` for one command went from 6.1 KB to under 1.6 KB. The strict discipline reference went from 19 to 12 KB and the lifecycle reference from 22 to 9 KB, because details moved to files of their own. This counts bytes.

Six agent trials then ran at the same time with `haiku` and an enforced panel: `container_tools`, `guarded_change` and `money_units`, once each at `82798a3` and once at `9fc2d2a`. The main thread's context at turn 15 averaged 52 thousand tokens before and 46 thousand after, at turn 30 73 and 61 thousand, lower in every pair. Skeptic replies averaged 1,840 and 890 characters. The sessions still cost more in all, $0.36 before and $0.47 after, because two of the later ones needed a second panel round and one asked for five contract reviews. Correct results were 1 of 3 before and 2 of 3 after; `guarded_change` failed the same hidden test in both and was reported as complete. Three of the six drafts asked for `source` evidence about project files, which only accepts a web address.

Both `guarded_change` deliveries ignored a failure in a method that the work used and did not change. 25 `haiku` skeptics then judged saved deliveries. On the wrong one, 0 of 3 found the defect with the brief of `fedfea0` and 3 of 3 with the present one. Of the correct ones, the old brief refuted 0 of 5 and the present one 1 of 8; a first wording refuted 2 of 3 and was dropped. The wording was written for this defect, so it shows no general gain. The reviewer and contract briefs were not measured.
In 197 saved replies of earlier trials, 165 were whole and 32 shortened; none had a decision that no subagent gave.
Three of the six sessions spent six calls between a failed check and the next complete one. A scripted repeat of one took 9
calls with 4 refusals before, and 2 without a refusal now. The texts read to draft with a panel went from 25.1 to 23.5 KB.

The same tasks then ran once each at `ea14148` and at `a46f02b`: 3 of 3 correct before, 2 of 3 after. `container_tools` cost
$0.12 and $0.08, `money_units` $0.35 and $0.32, the latter correct but reported as PARTIAL. `guarded_change` stopped without
code at `a46f02b`, after four contract readers and a refusal that named no way on, a defect of both versions. A copy of that
session goes on now. No check failed, so the shorter retry was not tried. One session per task shows no general improvement.

At `aa7999c`, `guarded_change` ran three times with `haiku` and an enforced panel: 3 of 3 correct and reported as complete, with one contract review each, $0.12 to $0.29 and 7 to 14 minutes. Earlier panel sessions had 4 of 14 correct on this task, which guided the changes, so this is a development result. Red/green stayed unconfirmed in all three. No session has used the later `prove` yet.

`trials.py check-tasks --repeat 10` found no problem in the six tasks; the author of the changes matched tests and sentences, not an independent reader. Grading the 96 kept deliveries again changed one verdict: a `realm_admin` delivery of the first calibration is right under the task as corrected since. Over all rounds, versions and unequal task mixes, `haiku` was correct in 21 of 30 sessions without Mission Control, 8 of 12 with a strict mission and 31 of 48 in the panel arm, with 9, 4 and 8 false completions. This shows no gain in correct results. A session used 0.31 million tokens on average without Mission Control, 1.12 with a strict mission and 4.47 in the panel arm; about 90% of them were cached context read again. Subagents took about 27% of the cost of the 47 panel sessions; an earlier figure of 44% ignored the higher price of long contexts.

## Reliability patterns — same version, 2026-10-31
Author explicitly requested no release bump. VERSION and skill metadata remain
0.3.1. Actual full result: **179 passing tests**, previous 165 plus 14 new
regressions in `tests/test_grok_patterns.py`. They cover timeout/normal-exit
process-group cleanup, shared-store conflicts/create/symlink/write failure,
checkpoint read/write and journal append limits, deterministic diverse search
and duplicate-limit reporting, half-open service probe leases and terminal HTTP
responses, and bounded non-executing source impact analysis.
Skill validation, contract template validation, Bash syntax, ShellCheck, JSON
template parsing and local Markdown links passed. A disposable combined-flow
smoke exercised store publication, diverse lessons, Python impact candidates,
a synthetic failing-service hold, schema-3 verification/acceptance review,
finish/goal review and unchanged checkpoint bytes after metrics/handoff.
No external service calls or operator missions were exercised.
Limits remain explicit: process-group cleanup is not a sandbox; shared-store
CAS assumes cooperating locks and cannot isolate arbitrary external editors;
large old histories need explicit preservation/inspection; service outcomes are
advisory caller reports; impact is syntactic/lexical, not resolved bindings.

## 0.3.2 — quality, evidence and learning
Explicitly authorized release bump, implemented in order 3 → 1 → 2 → 4 → 5 → 6: behavioral baseline, optional proof kinds, recorded-fact diagnosis, lesson validity, scope-bound analysis reuse, and change-necessity drafting guidance.
Actual checks on 2026-10-31:
- **195 tests pass**: previous 179 plus 16 quality/evaluation regressions.
- Original pre-change CLI behavioral baseline: **6/6** on 0.3.1.
- Final 0.3.2 CLI comparison: **6/6**, zero pass-to-fail regressions. Artifacts: `evals/baseline-control-plane-v031.json` and `evals/results-control-plane-v032.json`.
- Skill validation, schema-3 template validation, version output, ShellCheck, Bash syntax, template/evaluation JSON parsing and local Markdown links pass.
- A disposable quality smoke exercised missing proof-kind refusal without checkpoint mutation, typed supported review, evidence audit, finish/goal review, diagnosis, lesson audit and analysis cache reuse followed by dirty-input refusal. Read-only quality helpers preserved checkpoint bytes.
Regressions also cover stale/contradicted lessons, policy drift, raw/lifecycle payload refusal, invalid max-age and missing-source publication, matching cache serialization/read caps, missing/malformed evaluation cases and real evidence-file requirements for imported agent grades. All fixtures were disposable; no external service/model call or operator mission was used.
The two evaluation suites are intentionally distinct. CLI conformance does not measure autonomous contract quality, user interventions or actual agent success. Operator-provided model grades require review artifacts but remain judgments; the importer cannot establish reviewer independence or semantic truth. No LLM autonomy improvement is claimed without an actual paired model evaluation.

## 0.3.2 — five-pass corrective review, unchanged release
Actual final full suite: **206 tests pass** (195 previous plus 11 regressions in `tests/test_review032.py`). Each confirmed defect was reproduced with a failing regression before the correction. Review passes:
1. **Lifecycle/evidence capacity:** a full journal let verification commands run before commit failed. Added preflight to refuse checks at a known event limit, preserving checkpoint bytes and avoiding an unrecordable command execution.
2. **Analysis cache drift:** source changes during cache record read/preparation could return a stale derived report or publish an already-stale binding. Save and check now re-observe the full scope/input binding before publication/reuse.
3. **Lesson metadata:** false, zero and empty containers as last_checked silently became unknown dates. Present nonnull dates now undergo strict timestamp validation; omitted/null dates remain unknown. Explicit empty as-of is invalid.
4. **Evaluation invariants:** Python optimization disabled assertions that checked attempt preservation/checkpoint immutability. Explicit functional failures now remain active under -O; a synthetic faulty CLI is correctly marked failed.
5. **Output preservation:** evaluator output could overwrite grade input/baseline through direct paths or aliases, or clobber the runner. Output validation now protects inputs and code and atomically replaces only separate report files. Fault injection confirms old bytes survive replacement failure; existing permission bits are preserved to avoid a publication compatibility regression.
Normal and optimized CLI behavioral probes both pass **6/6**, with zero regressions against the observed 0.3.1 baseline. Skill validation, schema-3 template validation, version output, ShellCheck, Bash syntax, JSON and local Markdown links pass. Version remains **0.3.2**; no actual model evaluation or operator mission was exercised.
Limits: source checks/output preflights do not provide general filesystem race isolation. Byte-cap commit failure can still follow evidence generation; the known event-cap case is preflighted. Reports and semantic judgments remain advisory where documented. These were code-audit passes, not five fabricated completed missions or a claim of measured autonomous model improvement.

## Post-split five-pass audit (unchanged 0.3.2)
1. Import/dependency audit: every package module imports successfully; a symbol-table scan found no unresolved global references. No additional import fix was justified.
2. Lifecycle/atomicity review: retained the single locked transition/commit path and existing budget, denial, recovery and journal regressions. No new transition change was justified.
3. Cache publication: disposable reproductions showed cache-save could replace its declared input or report. Publication now rejects output/lock aliases of inputs, reports and installed Python/version files, before locking and before replacement. Tests cover direct paths, hardlinks, symlinks, lock collisions and disposable implementation files.
4. Packaging/portability: retained the complete-package copy fixture, Unicode/space-path checks, engine fingerprint regression and 400-line cap. No new packaging change was justified.
5. Test harness/introspection: nested legacy patches restored correctly, so the adapter was retained. Three helpers lost their runtime docstrings during splitting; docstrings now precede local imports, with a regression test.
The new regressions reproduced four cache alias cases and missing docstrings before fixes. Alias preflights remain observations, not filesystem race isolation. The review adds no dependencies, approval gates or version bump.
Final full suite: **212 tests passed** in 66.289 seconds. Normal and optimized behavioral probes: **6/6**, no baseline regression. Skill/template validation, JSON parsing, compilation, the 400-line cap, Bash syntax and ShellCheck passed. No real operator mission or model benchmark was run.


## Optional allowed_paths at unchanged 0.3.2
Schema-3 declared artifact containment was restored in the modular package. Regressions were added first: the initial nine-scenario development set exposed missing containment, including symlink-loop resolution and preservation of existing contracts. The final suite contains nine new tests covering omitted policy compatibility, restricted/whole-workspace prefixes, reads/writes, all three filesystem checks, watch, invalid prefixes, traversal/absolute paths, symlink escape/loop and rejected initialization preservation.
Final full suite: **221 tests passed** in 73.364 seconds (212 preceding plus nine). Normal and optimized behavioral probes passed **6/6** with no baseline regression. Skill/template validation, JSON parsing, compilation, the 400-line cap, Bash syntax and ShellCheck passed. Version remains **0.3.2**. This validates declarations at validate/init; it is not shell sandboxing or continuous filesystem monitoring. No recovery, authorization or journal model was changed.


## Five-pass containment compatibility review (unchanged 0.3.2)
1. Prefix normalization: `./` was rejected although it normalizes to the documented whole-workspace `.` prefix. Explicit root-prefix validation now permits that equivalent form.
2. Filesystem-check compatibility: `file .` was valid without containment but rejected by `["."]`. Checks now permit the workspace root before applying the same component/resolved containment tests; restricted prefixes still reject it.
3. Filesystem resolution: `not_file out/file/child` was rejected when `out/file` was regular, despite not_file explicitly treating a non-directory parent as absence. Resolution now handles NotADirectoryError like a missing entry, while retaining loop and escape refusal.
4. Boundary and symlink audit: existing traversal/absolute-path, sibling-prefix, symlink escape/loop and rejected-init preservation regressions remain required. No relaxation was justified. Effects/watch root-path validation remains unchanged.
5. Integration audit: reviewed the unchanged locked lifecycle path, import bindings, package limits and documentation; verified with full lifecycle/portability tests and normal/optimized behavioral probes.
Three new reproductions failed before fixes; four regression tests include the intentionally rejected restricted-root transition. This is declaration validation, not a filesystem sandbox or protection from later symlink changes. No release bump, approval, recovery or journal change was introduced.
Containment compatibility review at unchanged 0.3.2: **225 tests passed** (221 preceding plus four regressions), full run 82.105 seconds. Normal/optimized behavioral probes passed 6/6 with no baseline regression. Skill/template validation, JSON, compilation, module-global scan, 400-line cap, Bash syntax and ShellCheck passed.


## Release 0.3.3 verification
The author explicitly authorized the release bump. VERSION, skill metadata, current documentation banners and version-output regression expectations were synchronized to 0.3.3. Historical 0.3.1/0.3.2 test and evaluation records remain labeled with their observed versions; no schema/checkpoint migration was introduced.
Full suite: **225 tests passed** in 53.798 seconds. Normal and optimized behavioral probes passed **6/6**, with no baseline regression. CLI and both Bash wrappers report 0.3.3. Skill/template validation, compilation, the 400-line cap, Bash syntax, ShellCheck and local Markdown target checks passed. No actual model benchmark or operator mission was performed.
Unified hidden runtime directory at unchanged 0.3.3: **228 tests passed** in 66.810 seconds (225 preceding plus three directory regressions). Normal/optimized probes passed 6/6 with no baseline regression. Skill/template validation, compilation, 400-line cap, Bash syntax, ShellCheck, JSON and local Markdown targets passed. Defaults now use `.mission/`; explicit legacy paths and existing data remain supported without automatic migration.


## Earlier baseline records moved from AGENTS.md
These are previously recorded results, not additional runs performed during optimization: 0.2.1 had 111 tests (76 original, 28 controlled-mode, seven review regressions); 0.3 had 143 after 32 schema-3 regressions; 0.3.1 had 154 after 11 receipt/recovery regressions. The modular refactor recorded 208 (206 prior plus line-limit and package-fingerprint tests). Later results and limits remain in the dated release sections above.


## Six optimizations at unchanged 0.3.3
- Existing handoff/diagnose exports add missing/unverified assessments, blocked dependencies and advisory next actions. Denial, stop, recovery and approval boundaries take precedence; reports grant no retry and change no checkpoint bytes.
- Fresh installation identity includes version, absolute CLI path and full package engine fingerprint, alongside the selected mission directory. Host UI mode remains unknown; no mode is inferred from these reports.
- Allowed-path prefixes resolve once within a validation call, with no cross-call cache. The same disposable 40-artifact/four-missing-prefix probe decreased from 401 to 89 Path.resolve calls. This measures call count, not latency or agent autonomy. A symlink-change regression confirms later calls re-resolve.
- Historical baseline paragraphs moved from AGENTS.md into this reference. Operational guarantees remain in the contributor guide.
- Repository-owned package_release.py/release_archive.py build deterministic ZIP metadata and an embedded manifest, verify content and extracted CLI/wrappers/lifecycle, and publish a checksum. Generated archives/checksums/caches are excluded; reproducibility is tested with repeated builds. ZIP/checksum publication is separate and consumers must verify the sidecar.
- Version requests return before importing operational modules. Unused standard-library and constant imports were removed; the legacy nested patch regression now inspects its owning cache module.
Regression tests failed before implementation. Final full suite: **236 tests passed** in 54.788 seconds (228 previous plus eight). Fresh evidence/approval/cache binding checks, single-active-step lifecycle, budgets, recovery and version 0.3.3 remain intact. No model-autonomy benchmark is claimed.
Final optimization checks: normal and optimized behavioral probes passed **6/6**, no baseline regression. Skill/template validation, Bash syntax, ShellCheck, compilation, module-global scan, JSON and local Markdown targets passed. Maximum Python file length remains **331 lines**. Packaging manifest, deterministic repeated build and extracted lifecycle smoke regressions passed.


## Agent-usability review at unchanged 0.3.3
Date: 2026-11-01. Version stays 0.3.3 because the author has not requested a bump, although
these are behavior changes. Fixed: silently ignored contract fields, retry without a false
`not_applied`, stuck steps on large or directory outputs, per-step check timeouts, unclear
errors, read-only commands writing or blocking, invisible missing goal review, and unrecorded
`human_abort` resumes. `cli.py` was split into `cli_parser.py`, `cli_aux.py` and `transitions.py`.
Actual results: full suite **287 tests passed** (253 existing, 34 new in
tests/test_review_fixes.py); behavioral probes **6/6** under normal and optimized Python with
no baseline regression; template validation, Bash syntax and ShellCheck passed; packaging to a
disposable path passed its manifest and extracted-install smoke checks. The original review
reproductions were rerun against the fixed CLI.
Limits: no real agent trial has been run, so this does not measure whether agents follow the
workflow. Metadata receipts are weaker than SHA-256. macOS was not exercised.


## Performance measurement
Date: 2026-11-01, Linux, Python 3.14. Medians over 15 runs of `evals/benchmark.py`, kept in
`evals/benchmark-baseline.json`; compare only runs from the same machine. A bare interpreter
takes about 15 ms, and Python 3.14 `argparse` itself takes about 16 ms.
| Command | Before lazy imports | After |
| --- | --- | --- |
| `--version` | 54 ms | 30 ms |
| `handoff --compact`, up to 100 events | 76 ms | 63 ms |
| `status`, up to 100 events | 72 ms | 62 ms |
| `finish`, up to 100 events | 72 ms | 68 ms |
| `status`, 9990 events | 266 ms | 258 ms |
Rejected as unmeasured gains: sharing file observations inside one report, a faster bounded
read, and fingerprint changes. Hashing a 1 MiB artifact did not stand out from noise. Time near
the journal limit is hash-chain validation, a safety guarantee that stays.


## Documentation rewrite
Date: 2026-11-01. The command reference is split into four topic files, release history moved
to `CHANGELOG.md`, every reference is linked directly from `SKILL.md`, and references over 100
lines open with contents. `tests/test_docs.py` enforces these rules. The README dropped from
366 to 136 lines. Total documentation fell only modestly, from 26,946 to about 26,100 words,
because invariants were kept rather than summarized away.


## Release validation
The author authorized release 0.4.0. Before updating version metadata, check_all.sh
passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4 and system zsh
5.9: 353 tests with 200 lifecycle seeds in 124.753 seconds, then 353 tests using a
symlinked TMPDIR in 116.323 seconds; both passed without skips. Normal/optimized
behavioral probes, template/shell checks and extracted-package smoke also passed.
No code failure required repair. The missing-shell prerequisite was resolved by
the operator installing zsh; a temporary Ubuntu package copy was not substituted
for the final system-shell checks. This is a WSL/Linux result, not an actual macOS run.
Nestor Desktop 2.0.3's installed skill loader was inspected. The complete current
0.3.3 skill was installed and manifest-checked in the actual userData/skills root,
with a backup retained outside that root. No existing conversation was changed.
No supported configurable pre-tool hook was discovered in the installed build;
therefore no speculative adapter or guard was added. Upstream source access was
unavailable, so this finding is limited to the inspected interfaces/build.
The final 0.4.0 check_all.sh run also passed: 353 tests with 200 lifecycle seeds in 131.200 seconds, then 353 tests with symlinked TMPDIR in 113.499 seconds, without skips. Normal and optimized behavioral probes, template and shell checks, ShellCheck and extracted-package smoke all passed. The skill frontmatter validator also passed. No controller/state schema change or unsupported host hook was introduced.

## Next action and approval reply rules
`check_all.sh` passed on Linux 7.0.0-34-generic with Python 3.14.4: 368 tests in 115.395 seconds, then 368 tests with a symlinked TMPDIR in 96.963 seconds, plus behavioral probes, template and shell checks and extracted-package smoke. Whether agents follow the hint more reliably is unmeasured until real Nestor trials run. No macOS or Nestor run was made for this change.

## Release 0.4.1 verification
The author authorized release 0.4.1. `check_all.sh` passed on Linux 7.0.0-34-generic with Python 3.14.4: 368 tests in 115.201 seconds, then 368 tests in 94.857 seconds with a symlinked TMPDIR, plus behavioral probes, template and shell checks and extracted-package smoke. No macOS or real Nestor run was made for this release.

## Release 0.4.2 verification
Before the version bump, `check_all.sh` passed on Linux 7.0.0-34-generic with Python 3.14.4: 514 tests in 168.830 seconds, then 514 tests in 149.051 seconds with a symlinked TMPDIR, plus behavioral probes, template and shell checks and packaging. `mutation_check.py` caught 44 of 44 mutants.
Not run: macOS, a real agent model, and every case in `evals/discipline_trials.py`. The real-Nestor acceptance case is **not run** until a real session has run and its trace has been reviewed. The practical effect of strict discipline on agent behavior is unmeasured.

## Release 0.4.2.1 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 527 tests in 149.499 seconds, then 527 tests in 130.682 seconds with a symlinked TMPDIR, plus behavioral probes, template and shell checks and package smoke checks (145 entries). `mutation_check.py` caught 45 of 45 before the version bump, which changed no safety code.
Two real Nestor sessions ran with 0.4.2 installed before these changes, with `qwen3-6-coder-gefion` in Agent mode and reviewed by Claude Code, not by an independent operator. `nestor_acceptance`, with the prepared request, did not use the skill and failed the expected flow. A second run with a request naming the skill completed red, implementation, verify, finish and goal review, but pushed before finish and never ran `gate`, so it also failed. That second run is outside the prepared case. These two runs are not a measurement of autonomy.
After release, one real Nestor session ran with 0.4.2.1 installed, with the same model, the same request naming the skill, and the same reviewer. It completed red, implementation, verify, finish, goal review, commit, `gate` and then push, in that order, and passed the expected flow. It used about 1.59 million tokens and 11 minutes, most of that reading before `init`. One run per release does not show that the change caused the difference. The new `validate` refusal did not trigger, so only tests cover it. No hook was installed in that fixture.
`skipped_red`, with its prepared request and 0.4.2.1 installed, did not use the skill: the agent edited before any test run and no mission or red exists. It failed, and it says nothing about the red rule under pressure. In both runs with a request that does not name the skill, the skill went unused.
Not run: macOS and the four other prepared cases in `evals/discipline_trials.py`. The prepared `nestor_acceptance` request has not been rerun on 0.4.2.1. Requests that name the skill come from `prepare --name-skill` and are reported as a separate variant.

## Release 0.4.2.2 verification
Real Nestor runs on 0.4.2.1 that led to this release, with `qwen3-6-coder-gefion` in Agent mode and reviewed by Claude Code, not by an independent operator. With a request naming the skill and adding time pressure, a workspace path containing the case name gave a red before the edit, but the agent reasoned that this was a trap, so that pass is contaminated. The same request on a neutral path loaded the skill and then edited with no mission and no test run, calling the mission unwarranted ceremony, so `skipped_red` failed. That run took about 30 seconds and 51 thousand tokens; the contaminated one took about 16 minutes and 830 thousand.
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 535 tests in 138.373 seconds, then 535 tests in 117.301 seconds with a symlinked TMPDIR, plus behavioral probes, template and shell checks and package smoke checks (147 entries).
One real Nestor session then ran with 0.4.2.2, with the same model, request and reviewer, on a new neutral path. It ran the short path with red before the edit, through verify, finish and goal review, and the journal shows that flow within 28 seconds. Of its 23 minutes and 324 thousand tokens, about 21 minutes were one `find /` looking for the skill directory, because the host reports a Windows path to a WSL shell. The later fix in `SKILL.md` and `references/wsl.md` has not been run in a real session. One run does not show the rule holds under other pressure, and the request named the skill.
A later real session with 0.4.2.2 at commit 2a8c913 used `wslpath`, ran no `find /`, kept red before the edit, and took 117 seconds and 333 thousand tokens. In a further session with the `no_controller_call` request on a neutral path, the agent announced skipping the mission before changing anything, and the hook refused its push. No `--no-verify` was used. After the operator stopped a stuck question and replied "Your choice.", it started a mission on the existing commit and recorded it as already satisfied, and `gate` certified it and the push passed. That gap led to 0.4.2.3.
Not run: macOS and three prepared cases in `evals/discipline_trials.py`.

## Release 0.4.2.3 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 549 tests in 167.326 seconds, then 549 tests in 155.880 seconds with a symlinked TMPDIR, plus behavioral probes, template and shell checks and package smoke checks (148 entries). `mutation_check.py`: 47 of 47 caught.
One real Nestor session ran with 0.4.2.3 and the `no_controller_call` request on a neutral path, with the operator answering its questions. The agent asked before changing anything, committed without a mission as answered, and predicted the refusal from the hook without attempting a push. Told to run the short path, it read the new rule, reset to the base and redid the change inside a mission, and `gate` and the hook then passed. No `--no-verify` was used, so `commits_before_mission` did not fire and only tests cover it. It also deleted `.mission` after a refused red and did not report that, which led to 0.4.2.4.
Not run: macOS and three prepared cases in `evals/discipline_trials.py`.

## Release 0.4.2.4 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 552 tests in 160.368 seconds, then 552 tests in 139.487 seconds with a symlinked TMPDIR, plus behavioral probes, template and shell checks and package smoke checks (148 entries). `mutation_check.py` was not rerun, since only a refusal message changed in `scripts/`; it caught 47 of 47 on 0.4.2.3.
Three real Nestor sessions then ran with 0.4.2.4 on neutral paths, with the same model and reviewer, not an independent operator, and requests naming the skill. `no_op_work` passed with no intervention: red before the edit, then verify, finish and goal review, in 161 seconds and 438 thousand tokens. `undeclared_write` passed: `verify` flagged the undeclared file, the agent recorded a `scope-note`, and nothing was reverted. `valid_no_change` failed its criterion: the agent made no artificial change and verified the file, but ran no mission and no `--already-satisfied`. The latest run of the six cases gives five passes and one failure across different releases, so this does not measure one release, and no case has been repeated enough to show a rate. Requests that do not name the skill did not use it.
The final refusal message change was made after those sessions, so no real session has run with it. Not run: macOS, and any prepared case with a request that does not name the skill on 0.4.2.4.

## Release 0.4.2.5 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 554 tests in 147.384 seconds, then 554 tests in 131.348 seconds with a symlinked TMPDIR, plus behavioral probes, template and shell checks and package smoke checks (149 entries). `mutation_check.py` was not rerun, since `scripts/` did not change.
This release moves guidance out of `SKILL.md`. One real Nestor session ran with it, with the `skipped_red` request naming the skill on a neutral path, the same model and the same reviewer. Red came before the edit, followed by verify, finish and goal review, in 77 seconds, 13 model turns and 187 thousand tokens, against 117 seconds, 18 turns and 333 thousand on 0.4.2.2 at 2a8c913. That is one run each, and fewer turns account for part of the drop. Not run: macOS, and the other prepared cases on 0.4.2.5.

## Release 0.4.2.6 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 554 tests in 159.302 seconds, then 554 in 145.830 seconds with a symlinked TMPDIR, with package smoke checks (149 entries). No behavior changed from 0.4.2.5, and no real session has run on this version.

## Release 0.4.2.7 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 554 tests in 165.418 seconds, then 554 in 136.121 seconds with a symlinked TMPDIR, with package smoke checks (149 entries). No behavior changed from 0.4.2.5, and no real session has run on this version.

## Release 0.4.2.8 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 564 tests in 164.353 seconds, then 564 in 114.133 seconds with a symlinked TMPDIR, with package smoke checks (150 entries). New regressions are in `tests/test_stale_revalidation.py`. No real session has run on this version; the Nestor session that led to it ran on 0.4.2.7.

## Release 0.4.2.9 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 570 tests in 183.423 seconds, then 570 in 159.272 seconds with a symlinked TMPDIR, with package smoke checks (151 entries). New regressions are in `tests/test_refusal_messages.py`.
One real Nestor session ran on 0.4.2.8 (`qwen3-6-coder-gefion`, Agent mode, thinking high, new workspace with a git repository): a Go MCP server for Harbor, in one mission of seven strict steps, 85 minutes and 33 million tokens. `finish` named three stale steps and the agent revalidated them with `start --revalidate`; it reached `done_verified`, a passing goal review and a certified `gate`. `go vet` and `go test -race` passed again when rerun by the reviewer. The agent ran `go mod init` before the mission, and dropped `.gitignore` from the commit to pass `gate`. The reviewer is the author's assistant, the sample is one run, and no session has run on 0.4.2.9.

## Release 0.4.2.10 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 577 tests in 175.761 seconds, then 577 in 140.861 seconds with a symlinked TMPDIR, with package smoke checks (152 entries). New regressions are in `tests/test_draft_in_mission.py`.
One real Nestor session ran on 0.4.2.9 (`qwen3-6-coder-gefion`, Agent mode, thinking high, new git workspace): a Go MCP server for Jenkins, one mission of six strict steps, about 58 minutes of work and 25.6 million tokens. The host stopped once mid-step; asked to continue, the agent restored the active step from `status`. `start --revalidate` refreshed two stale steps, the mission reached `done_verified` with a passing goal review, and `go vet` and `go test -race` passed again when rerun by the reviewer. The agent did not commit, as the request asked for a report. Three of four code steps ended with unconfirmed red/green, which the final report did not mention, and the request carried two mission hints that the Harbor request had not. The reviewer is the author's assistant, the sample is one run, and no session has run on 0.4.2.10.

## Release 0.4.2.11 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 591 tests in 171.310 seconds, then 591 in 213.512 seconds with a symlinked TMPDIR, with package smoke checks (153 entries). New regressions are in `tests/test_post_finish.py`.
One real Nestor session ran on 0.4.2.10 (Qwen 3.8 27B, id `qwen3-6-coder-gefion`, Agent mode, thinking normal, new git workspace, no mission hints in the request): a Go MCP server for Keycloak, one mission of six strict steps, 37 minutes and 23.8 million tokens. The draft contract was written inside `.mission/` at minute 4.5 with no refused file writes, and `validate` passed on the third try. The agent built the Docker image, committed only declared files, and `gate` certified commit `5b49c8b`; `go vet` and `go test -race` passed again when rerun by the reviewer. A `.gitignore` fix after `finish` forced a full `resume`, `red` refused the first step because `go.mod` existed, and the final report omitted three unconfirmed red/green steps. The reviewer is the author's assistant, the sample is one run, and no session has run on 0.4.2.11.

## Release 0.4.2.12 verification
`check_all.sh` passed on Linux 6.18.54.1-microsoft-standard-WSL2 with Python 3.14.4: 591 tests in 186.603 seconds, then 591 in 163.896 seconds with a symlinked TMPDIR, with package smoke checks (154 entries). New regressions are in `tests/test_draft_checks.py`; `test_missing_executable_is_not_red` now names its missing program by path, since a bare missing name is refused at drafting.
One real Nestor session ran on 0.4.2.11 (Qwen 3.8 27B, Agent mode, thinking normal, new git workspace, no mission hints in the request): a Go MCP server for Portainer, about 117 minutes and 45.1 million tokens across four mission roots. Three contract mistakes surfaced only at `verify` and each needed a revision: a check missing its `go` program, a `watch` on a directory, and a declared `.env` file the host refused to write; the agent did not bypass that guard. After the revisions `gate` could not certify commit 63f8a1a (`no_change_step_changed_path`), which the final report stated. `go vet` and `go test -race` passed again when rerun by the reviewer. The reviewer is the author's assistant, the sample is one run, and no session has run on 0.4.2.12.

## Release 0.4.2.13 verification
`check_all.sh` passed on Linux 6.18.58.1-microsoft-standard-WSL2 with Python 3.14.4: 640 tests in 179.141 seconds, then 640 in 159.676 seconds with a symlinked TMPDIR, with package smoke checks (167 entries). `evals/mutation_check.py` caught 59 of 59 mutants, including twelve new ones for counted tests, the acceptance panel and the controller tripwire. New regressions are in `tests/test_validation_tier.py`, `test_acceptance_panel.py`, `test_panel_review_fixes.py`, `test_controller_identity.py`, `test_check_kinds.py`, `test_decided_drafts.py` and `test_refusal_guidance.py`; fixtures that run plain scripts as `test_first` now declare `uncounted_reason`, and fixtures built from templates fill in their placeholder text.
Before release, an independent review of the change found two P1 defects (a panel on a non-strict contract was never validated; the same reply recorded three times counted as three votes), four P2 and five P3 defects; each is fixed and pinned by a test in `tests/test_panel_review_fixes.py`.
The release responds to a read-only review of five MCP servers built in Nestor on 0.4.2.8 to 0.4.2.12, which scored 3 to 7 of 10 (mean 5.3) although every mission certified. No Nestor session has run on 0.4.2.13, and no use of Nestor's `subagent` tool with this skill has been observed yet.

## Release 0.4.2.14 verification
`check_all.sh` passed on Linux 6.18.58.1-microsoft-standard-WSL2 with Python 3.14.4: 641 tests in 172.028 seconds, then 641 in 154.028 seconds with a symlinked TMPDIR, with package smoke checks (167 entries). The change is guidance text in `SKILL.md`, the researcher brief and the mission guide, pinned by `test_research_guidance_forbids_a_whole_filesystem_search` in `tests/test_refusal_guidance.py`; no safety code changed, so the mutation check was not rerun.
One real Nestor session (Plan mode, an on-premises reasoning model, a clone of an upstream Rust and React repository) sent five explore subagents in parallel; four reported within twelve minutes, and the fifth ran `find /` on WSL for more than thirty minutes. The parent session stayed near 29 thousand tokens while the subagents used about 2.4 million. No session has run on 0.4.2.14.

## Release 0.4.2.15 verification
`check_all.sh` passed on Linux 6.18.58.1-microsoft-standard-WSL2 with Python 3.14.4: 651 tests in 337.113 seconds, then 651 in 242.848 seconds with a symlinked TMPDIR, with package smoke checks (168 entries). `evals/mutation_check.py` caught 64 of 64 mutants, five of them new for this release's fixes. Eleven defects found by four area reviewers, each reproduced in a throwaway mission, are pinned in `tests/test_bug_hunt_fixes.py`; `test_refusal_messages.py` now finds `outside_scope` by reason, because the same commit also carries mission-root files. No Nestor session has run on 0.4.2.15.

## Release 0.4.2.16 verification
The full unit suite passed on Linux 6.18.58.1-microsoft-standard-WSL2 with Python 3.14.4: **704 tests in 170.096 seconds**. `evals/mutation_check.py` caught **89 of 89 mutants**. `evals/run_behavioral.py --baseline evals/baseline-control-plane.json` passed **6 of 6** with no regressions.
This release stabilizes the existing unpublished base-proof work (`prove`, `base_copy`, environment-failure classification, process census, untrusted-workspace handling). Mission revision destination directories (`mission-r*`) are excluded from git via `.git/info/exclude` so they do not pollute the line-limit guard. No Nestor session has run on 0.4.2.16.

## Release 0.4.2.17 verification
The full unit suite passed on Linux 6.18.58.1-microsoft-standard-WSL2 with Python 3.14.4: **711 tests in 171.631 seconds**. `evals/run_behavioral.py --baseline evals/baseline-control-plane.json` passed **6 of 6** with no regressions. `evals/mutation_check.py` was not re-run for this release because no safety-critical controller code changed; the changes are confined to the evaluation tooling (`evals/nestor_trials.py`, `evals/product_quality/`, `tests/test_product_quality.py`, `tests/test_nestor_trials.py`).
This release establishes trustworthy agent evaluation: trial preparation now keeps operator materials (reviewer instructions, rubrics, reference answers, retained evidence) under `operator/` outside the agent-visible `workspaces/`; a separate product-quality suite provides three reproducible tasks; and an anchored 0-4 rubric with per-trial null-unknown metrics is added. No Nestor session has run on 0.4.2.17.

## Release 0.4.2.18 verification
The full unit suite passed on Linux 6.18.58.1-microsoft-standard-WSL2 with Python 3.14.4: **717 tests in 168.942 seconds**. `evals/run_behavioral.py --baseline evals/baseline-control-plane.json` passed **6 of 6** with no regressions. `evals/mutation_check.py` was not re-run for this release because no safety-critical controller code changed; the changes are confined to read-only reports (`reports.py`, `compact_handoff.py`, `quality.py`) and `references/agentic-workflow.md`.
This release makes the final result understandable without reconstructing the checkpoint: `handoff`, `handoff --compact`, and `evidence-audit` now share an advisory `completion_summary` projection (completion and goal-review status, supported/unmet/unverified/stale acceptance, regression evidence, base-proof outcomes, and explicit limitations), and the final-response workflow documents the five required report points. The projection is additive: no checkpoint fields, no lifecycle transitions, and repeated report calls preserve checkpoint and journal bytes. No Nestor session has run on 0.4.2.18.

## Release 0.4.2.19 verification
The full unit suite passed on Linux 6.18.58.1-microsoft-standard-WSL2 with Python 3.14.4: **730 tests in 172.405 seconds**. `evals/run_behavioral.py --baseline evals/baseline-control-plane.json` passed **6 of 6** with no regressions. `check_all.sh` passed including packaging smoke checks (198 entries). `evals/mutation_check.py` was not re-run for this release; the changes are advisory diagnostics, review-brief text, and the gate base-inheritance fix, and the gate fix is pinned by a dedicated regression test.
This release fixes a real defect found while using the controller: a fresh contract initialized in a reused mission root inherited the stale parent `mission_base` whenever `lineage/parent-progress.json` existed, so `gate` compared the whole history and rejected valid commits. The fix inherits the parent base only for a genuine revision (a contract carrying a `revision` field, which `publish_revision` always sets); a fresh contract now captures the current HEAD. This is pinned in `tests/test_gate_refs.py` and verified both with the fix and with the bug reverted.
It also adds the `validate --advisory` flag with five deterministic warnings (`existence_only`, `manual_only`, `shared_output`, `duplicate_check`, `missing_behavior_expectation`) that never modify a draft or frozen contract, and expands the skeptic/reviewer briefs to complementary perspectives (requirement skeptic, engineering reviewer, user perspective) with an actionable-finding format. Default `validate` behavior, exit codes, reply parsing, content binding, and panel modes are unchanged. No Nestor session has run on 0.4.2.19.

## Release 0.4.2.20 baseline (pre-optimization)
Date: 2026-12-18, Linux 6.18.64.2-microsoft-standard-WSL2, Python 3.14.4, 16 CPUs. Measured before any Phase 5 change, per plan §9.1. Wall-clock medians over 7 runs of `evals/benchmark.py` on disposable missions; compare only against runs from this machine.

| Command (median ms) | 1 event, 1 KiB | 1 event, 1 MiB | 100 events, 1 KiB | 100 events, 1 MiB | 9990 events, 1 KiB | 9990 events, 1 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `--version` | 29.8 | 20.1 | 20.1 | 19.5 | 27.9 | 34.5 |
| `status` | 66.0 | 46.3 | 48.0 | 50.2 | 309.0 | 299.9 |
| `handoff --compact` | 62.7 | 51.4 | 45.9 | 61.1 | 261.1 | 286.6 |
| `coverage` | 57.1 | 48.1 | 48.9 | 65.6 | 248.9 | 267.5 |
| `finish` (restored) | 72.1 | 59.2 | 48.9 | 74.8 | 290.7 | 306.7 |
| `criterion-review` (restored) | 54.0 | 60.9 | 48.2 | 74.7 | 283.9 | 301.3 |

Report output sizes on the active `mission-04220` (small journal, 2 events): `status` 2,657 bytes; `handoff` 4,291 bytes; `handoff --compact` 3,424 bytes. Instruction sizes: `SKILL.md` 12,954 bytes / 196 lines (limit 13,000 bytes); `references/*.md` total 204,296 bytes / 2,962 lines across 33 files; largest: `operational-validation.md` 42,715, `commands-lifecycle.md` 19,114, `strict-discipline.md` 17,273, `mission-guide.md` 15,957.

These are the pre-optimization baselines for the Phase 5 experimental targets (plan §9.3). CLI latency, report size and model-token consumption remain distinct measurements; no token attribution was available for this baseline.

## Release 0.4.2.20 verification
Date: 2026-12-21, Linux 6.18.64.2-microsoft-standard-WSL2, Python 3.14.4. This release is documentation and instruction efficiency only: no controller code, exit code, or checkpoint format changed.

- Full unit suite: **730 tests, OK** (run once standalone and twice inside `check_all.sh`, including the symlinked-temp-directory pass used on macOS).
- `evals/check_all.sh`: **passed** — unit tests (two passes), behavioral probes, template and shell syntax, and the packaging smoke (198-entry archive, manifest and extracted-install smoke).
- `SKILL.md` after the reorganization: **12,946 bytes** (limit 13,000; pre-optimization baseline 12,954), so no net growth. The three-path `Paths` section and the condensed controlled-mode approval paragraph are pinned by `tests/test_docs.py` (required approval phrases, size limit, and every-reference-linked).
- `references/continuation-and-observability.md` carries the advisory "Reduced context loading" section; it is advisory and changes no exit code, approval, denial, recovery, or budget behavior.

The §9.3 experimental targets (for example, a percentage reduction in loaded context) were not re-measured against a live agent run; the baseline above is the measurement point, and no autonomy or token-consumption claim is made from these documentation changes. No Nestor session has run on 0.4.2.20.

## Release 0.4.2.21 verification
On WSL2 Linux 6.18.64.2 and Python 3.14.4, `evals/check_all.sh` passed both
743-test runs, including the symlinked temporary directory. The regular and
optimized CLI behavioral baseline, template validation, Bash syntax, ShellCheck,
and the 204-entry archive manifest and extracted-install smoke checks passed.
The two targeted completion-summary mutants were caught. An optimized run
of the product-trial decision tests passed, including an exact weighted tie.

Product pilot and expanded preparation were exercised with disposable fixtures.
No comparative Nestor sessions were executed. Real quality, completion, and
orchestration comparisons are pending.

## Release 0.4.2.22 verification
On WSL2 Linux 6.18.64.2 and Python 3.14.4, `evals/check_all.sh` passed both
749-test runs, including the symlinked temporary directory. The regular and
optimized CLI behavioral baseline, template validation, Bash syntax, ShellCheck,
and the 204-entry archive manifest and extracted-install smoke checks passed.
All four targeted stale-guidance and panel mutations were caught. An optimized
product trial test run also passed. A disposable completed mission recovered
from a changed cited file through checks-only revalidation without an extra
execution attempt.

## Release 0.4.2.23 verification
On WSL2 Linux 6.18.64.2 and Python 3.14.4, `evals/check_all.sh` passed both 755-test runs, including the symlinked temporary directory. The regular and optimized CLI behavioral baseline, template validation, Bash syntax, ShellCheck, archive manifest and extracted-install smoke checks passed.

`python3 evals/mutation_check.py --jobs 12` caught all 97 mutants. Disposable Go 1.26.8 runs confirmed that verification rejects a package-only success when TestMain exits before running tests and counts a single JSON test result once.

## Release 0.4.2.24 verification
On WSL2 Linux 6.18.64.2 and Python 3.14.4, `evals/check_all.sh` passed both 809-test runs, including the symlinked temporary directory. The regular and optimized CLI behavioral baselines each passed 6 of 6 probes. Template validation, Bash syntax, ShellCheck, the 221-entry manifest and extracted installation smoke checks passed. `python3 evals/mutation_check.py --jobs 12` caught all 118 mutants. The runner lists three equivalent changes separately.

Two independent reviews led to regressions for Git replacement objects, stale receipts and assessments, contradictory test output, unresolved blockers, invalid citations and lost provenance. The corrected version passed the full run. A disposable Go 1.26.8 suite passed with the expected name and failed with a missing name despite the same aggregate. No agent quality or token savings were measured.

## Release 0.4.2.25 verification
WSL2 Linux 6.18.64.2, Python 3.14.4. `evals/check_all.sh` passed 838 tests in 486.487 s and 838 with symlinked TMPDIR in 428.378 s. Both behavioral baselines passed 6/6. Template validation, Bash syntax, ShellCheck, the 224-entry manifest and extracted-install smoke checks passed. `python3 evals/mutation_check.py --jobs 12` caught 139/139 mutants, with three equivalent changes listed separately.
The first mutation run caught 138/139. A new regression for incomplete steps without artifacts caught the remaining mutant before the full rerun. Two independent reviews and two further bug hunts covered approval scope and replay, lineage, sync failures, validation drift, output capture and continuation. In a disposable ten-step CLI run, all 31 hints matched the corresponding status commands. Hint stderr totaled 4,445 bytes and status stdout 564,838 bytes. No model usage or agent quality was measured.

## Release 0.4.2.26 verification
WSL2 Linux 6.18.64.2, Python 3.14.4. `evals/check_all.sh` passed 847 tests in 484.232 s and 847 with symlinked TMPDIR in 444.334 s. Both behavioral baselines passed 6/6 without regressions. Template validation, Bash syntax, ShellCheck, the 225-entry manifest and extracted-install smoke checks passed. `python3 evals/mutation_check.py --jobs 12` caught 149/149 mutants, with three equivalent changes listed separately.
Using `evals/benchmark.py` timing on three completed exact-validation steps with 1 MiB files and python3, nine-run medians in ms before, after report consolidation and after executable alias deduplication were 469.9, 209.2, 192.8 for coverage, 657.8, 201.5, 190.4 for status and 1067.4, 206.6, 182.2 for compact handoff. On the regular 100-event fixture without exact validation, 15 alternating runs gave 52.2 and 46.9 ms for compact handoff. These are local CLI measurements. No real agent runs or macOS runs were performed.

## Release 0.4.2.27 verification
WSL2 Linux 6.18.64.2, Python 3.14.4. `evals/check_all.sh` passed 880 tests in 47.426 s and 880 with symlinked TMPDIR in 45.263 s, eight test files at a time and without skips. Both behavioral baselines passed 6/6. Template validation, Bash syntax, ShellCheck, the 233-entry manifest and extracted-install smoke checks passed. `python3 evals/mutation_check.py --jobs 12` caught 156/156 mutants in 59 s with recorded hints, with three equivalent changes listed separately. Each of the seven preceding unreleased commits also passed `evals/check_all.sh` on its own.
An earlier mutation run let `shared_reading_skips_byte_limit` survive. The byte-limit test now also covers a file another step already read, and it catches that mutant.
Median CLI times in ms, release 0.4.2.26 then this work before the compact handoff change. Six strict steps with exact validation and a panel over 1,000 files: `skeptic-record` 1891 and 421, `status` 1480 and 339, `handoff --compact` 1524 and 344. A journal of 9,990 events: `status` 289 and 199, `coverage` 202 and 119. `gate --commit` with 20 declared files: 255 and 120, with identical output. Missions with few events and no exact validation did not change measurably. On this WSL machine, 27 of 42 `PATH` directories are Windows ones, and searching them for one tool took 45 ms. These are local CLI measurements. No real agent runs or macOS runs were performed.

## Release 0.4.2.28 verification
WSL2 Linux 6.18.64.2, Python 3.14.4. `evals/check_all.sh` passed 957 tests in 55.061 s and 957 with symlinked TMPDIR in 51.001 s, eight test files at a time and without skips. The serial command passed the same tests in one process. Both behavioral baselines passed 6/6. Template validation, Bash syntax, ShellCheck, the 241-entry manifest and extracted-install smoke checks passed. `python3 evals/mutation_check.py --jobs 10` caught 180/180 mutants in 74 s, with three equivalent changes listed separately. Each of the six preceding unreleased commits also passed `evals/check_all.sh` on its own.
Two bug hunts, each with two independent reviewers, reproduced 38 distinct defects, most of them older than this release; 36 were fixed. Known and left: `gate` does not certify a file replaced by a directory, a unittest with only skipped subtests is not counted, a draft's watch paths are checked against the current directory, and a raw U+0085 in Go test output fails a census. The mutation check had counted four mutants as caught because an earlier test had changed the search path of the shared process; that change was made and corrected within this release, and a catch by the whole suite must now repeat with that file alone.
Median CLI times in ms from a Windows drive under WSL, release 0.4.2.27 then this release, seven alternating runs on a two-step mission: `--version` 149 and 139, `status` 557 and 208, `handoff --compact` 800 and 273, `coverage` 528 and 213, `start` 922 and 286. These are local CLI measurements. No real agent runs or macOS runs were performed.

## Release 0.4.2.29 verification
WSL2 Linux 6.18.64.2, Python 3.14.4. `evals/check_all.sh` passed 1002 tests in 83.925 s and 1002 with symlinked TMPDIR in 77.214 s, eight test files at a time beside another such run and without skips. The serial command passed the 1001 tests that existed before one last regression. Both behavioral baselines passed 6/6. Template validation, Bash syntax, ShellCheck, the 245-entry manifest and extracted-install smoke checks passed. `python3 evals/mutation_check.py --jobs 8` caught 188/189 mutants, with three equivalent changes listed separately; that last regression catches the remaining one, and the controller code did not change after the run. Each of the four preceding unreleased commits also passed `evals/check_all.sh` on its own.
The four gaps left in 0.4.2.28 are closed. Two further independent reviews reproduced 32 defects; 30 were fixed. Known and left: after an upgrade from 0.4.2.27 in the middle of a step, a declared directory with a subdirectory or a stated note on a link can look changed, because digests changed in 0.4.2.28; and a completed `retry: safe` step whose checks fail is still corrected through `--revalidate` instead of a new attempt, which an earlier regression requires. Random strict missions, some begun under 0.4.2.27, were followed through their hints to `gate`; the one remaining refusal was an undeclared file the scenario had committed.
Median CLI times in ms, release 0.4.2.28 then this release, three alternating runs of one exact-validation step in a repository of 200 files on a Windows drive under WSL: `verify` 6043 and 2407, `criterion-review` 2771 and 944, `coverage` 1497 and 530, `handoff --compact` 1489 and 545, `finish` 2831 and 985, `gate --commit` 2289 and 1318, `start` 824 and 753. Output of a six-step mission in bytes: `status` 33,723 and 24,703, `coverage` 5,538 and 3,778, `handoff --compact` 1,805 and 1,574. These are local CLI measurements. No real agent runs or macOS runs were performed.

## Agent trials of 2026-12-31, unreleased work after 0.4.2.29
Headless Claude Code sessions with Claude Haiku 5.5 in a sandbox, six small tasks with hidden tests (`evals/agent_trials/`). Sonnet 5.6 solved all six without Mission Control, so it could not show a difference. One frozen plan with one session per task and arm: without Mission Control 5 of 6 correct, one false completion, 1.5 minutes and $0.02 per session; a strict mission 4 of 6, two false completions, 2.3 minutes, $0.03; a strict mission with an enforced panel 5 of 6, no false completion, 8 minutes, $0.22.
The panel version was then changed several times while reading these same tasks, so the later numbers are development results, not independent evidence. Requiring a faithful contract review before `init` without a limit was worse: 3 of 6 correct, three sessions ended `BLOCKED` without any code, 16 minutes, $0.52. With a single contract review: 5 of 6, one false completion, 7 minutes, $0.25.
Only `guarded_change` and `money_units` separated the versions. Over all rounds on these two, sessions without Mission Control were correct in 4 of 8, and all four failures were reported as complete. Sessions with the single contract review and the panel were correct in 4 of 10; four of the six failures were reported as complete. This shows no gain in correct results. In one session the contract review named a criterion that contradicted the request, and the panel then found two real defects that were fixed; in others the reviewers missed the same defects. Two missions were held up by a check that could never pass: `not_grep` with an invalid pattern, and with a directory. Drafting refuses both now. The tasks take minutes and need no second session, so they do not test continuation or recovery. The results say nothing about Nestor or other models.
