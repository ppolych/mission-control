# Changelog

Test results for each release are in [the validation record](references/operational-validation.md).

## 0.4.3

- `red` and `prove` no longer take a run for red when the runner ran no tests, as Python 3.12 reports with a failing status. `red` also asks for a declared test file that does not exist yet, and `prove` copies declared tests that git ignores, so that their failure is not blamed on the missing implementation.
- Refusals name the command that is accepted then: after `resume`, for work that is already verified, after an approval request that a watched input made old, and for names that start with `-` or need quotes. Agents had spent several calls on a finished step.
- `validate` and the contract brief name a declared path inside the mission directory, which `init` refused only after the review was spent. The `init` command they show keeps `--workspace`, and a `verify` that is no list no longer hides the other problems.
- Fewer calls after a failed check. `verify` prints the last failure of a test run, which is not stored, and the hints and refusals join the commands up to the next `verify`; three of six recorded sessions needed six calls there. Steps with uncertain effects, manual checks or a spent budget keep the separate inspection. The templates declare `retry: safe` for steps that only edit local files; a contract that says nothing still means `inspect`.
- Fewer calls while drafting. `validate` names steps that change the same files, because each correction then has to be verified and reviewed twice. Background words that `request.text` lacks are noted, marked for the contract reader and no longer refuse a draft; a request sentence that nothing accounts for still does. A quote may leave out code marks, and the templates show `background`. Once the one contract review is saved, every hint and refusal names the `init` command that uses it; before, a session with four reviews found no way on.
- Hints join `finish` with the panel briefs, `init` with the first `start`, and the goal review with the metrics export. `coverage --compact` shows the start of long texts without quotes, and the skill and its drafting guides repeat less.
- Skeptics, reviewers and the contract reader check each place where a rule for every case applies, also in code that the work uses and did not change. The diff does not show that code, and reviewers had passed an ignored failure in it.
- The refusal of a reply about another version of the work or the draft no longer prints the code that would be accepted. Agent trials compare each saved reviewer reply with what the subagent said, which the controller cannot do.
- Refuse further skeptic votes on work that a majority already refuted. Before, votes on unchanged work could be added until they passed. Later objections still count.
- Refuse a panel reply that judges another version of the work. Briefs name the version and replies repeat it.
- `brief --save` keeps a long brief in the mission directory and prints a short prompt that names the file.
- `brief --role worker --step ID` writes the prompt for a subagent that does the active step, with its limits, the work so far and the checks that failed last.
- A reviewer sees the blocking findings of the previous version, and with `lifecycle` the checks that it can cite.
- After a refuted vote, the next action is to fix the work instead of asking for more votes. After three refused versions it is to report to the user.
- A schema-3 contract can hold the user's `request` word for word, and each criterion then quotes the words it stands for. Drafting refuses a quote that is not in the request or its documents, and a sentence or document that nothing accounts for. A criterion that misread the request used to pass its own tests.
- `brief --role contract` lets a subagent compare the draft with the request before `init`. With an enforced panel, `init` needs that review (`--contract-review`). There is one review: after a difference the agent corrects the draft and goes on. It refuses template text before a reviewer is asked, and `validate` mentions it. Votes and reviews may use emphasis or a final full stop. `init` also refuses template text in `request.text`.
- Every brief shows the request, and it wins over a criterion that disagrees with it. A skeptic refutes only for something that was asked, with a case it covers.
- The advice after a refuted vote names the commands that reopen the step. After an accepted version it is to report minor findings instead of starting another round.
- A skeptic compares what was asked to stay the same with the code from before the mission.
- `brief --save` warns when earlier versions got a brief but no recorded reply, because rounds that are not recorded never reach the limit.
- The scope check no longer reports the untracked bytecode that Python writes in `__pycache__`. A repository without a `.gitignore` made agents explain each file.
- Both contract templates leave the acceptance panel to decide, and `init` refuses the undecided text. `{"mode": "none"}` records that nobody else judges the work. Agents asked for a panel had finished without one.
- The mission guide and the contract template are now enough to draft a mission, and both drafting documents are shorter. Agents had read up to 45 KB of references before starting.
- After a draft was sent to its contract review, `validate` and `brief` say to `init` with that reply instead of asking for another review.
- A revision may live at `.mission/r2`. The controller's own lock and the parent mission are no longer counted as work, which had made `gate` refuse correct revisions.
- The advice names a command that works when the change came before `start`, when a confirmed finding must be fixed, when the user denied a step, and when an approval went stale. It also names the mission directory when that is not `.mission`. It moves on after an `unmet` criterion, an unknown origin, a partial recovery and a refused panel, and asks for the reviewer's reply before a change. The panel refusals give the same advice.
- `prove` works while a step is only checked again, so a regression test added for a refutation can be confirmed. It also works after `verify` while red/green is `unconfirmed`, and the next step then names it. Before, its refusal named a command that was refused too, and three of nine recorded sessions ran into that.
- Refusals name the active step or the open dependency. `finish` prints why red/green is unconfirmed.
- `revise` prints a summary and the next command, and `revision-diff` leaves out criteria that did not change.
- Drafting accepts short exact quotes, keeps separate chat lines apart, prints parts that can be copied back, and names the command for a review that says DIFFERS.
- A second trial runner no longer takes over a running trial.
- A mission that was revised points to its revision, so a new session does not continue the old one. The pointer is `revisions.txt` in the mission directory.
- Drafting names a demand that hides behind an inline code span, `etc.`, an indented line or a table row, and one common word no longer accounts for a sentence.
- Only an empty file with the exact lock name counts as the controller's own; any other file of that kind is judged as work.
- One `scope-note` can cover the paths of a directory that have no statement yet. It never changes a statement already made, also not `unknown`. `handoff --compact` and `verify` name at most five undeclared paths.
- `COMMAND --help` lists only the options of that command, and `--help` alone lists the commands. `status --compact` prints the compact handoff, and a full `status` starts with the next command.
- Skeptics, reviewers and the contract reader are asked for short replies, because the agent reads each reply and writes it to a file again.
- The strict discipline and lifecycle references are split. What a mission usually needs stays in them; the gate tables, how `prove` works and special cases moved to `references/strict-gate-and-proof.md` and `references/lifecycle-details.md`. `SKILL.md` is shorter and says that the mission guide is enough to draft a strict contract.
- Hints and receipts no longer repeat what the agent has just read or typed: the explanation of a review is given once, and `skeptic-record` prints only the start of a gap. `handoff --compact` leaves out empty counts, and reports keep the full text.
- `brief --save` says that the file is for the subagent. Agents had read it themselves.
- `evals/check_all.sh` runs its two passes of the tests at the same time on 16 or more processors.
- `SKILL.md`, the running rules and the panel rules are shorter: a mission with a panel reads about 26 KB of documents instead of 45. The panel has its own reference, `references/acceptance-panel.md`.
- `validate` names all problems of a draft at once. Agents had needed three to five attempts, each with their whole context.
- The contract templates show a tested code step, with the whole workspace allowed and without a manual check: agents had narrowed the paths by mistake and forgotten to assess the check.
- Name the valid check kinds and evidence kinds when a contract uses an unknown one, and name `handoff --compact` when `status` gets `--compact`.
- Running the same checks again no longer gives unchanged work a new version name, which had reopened a settled refutation on steps with `validation`. Votes recorded by an earlier release keep their old name only until the checks run again.
- A contract review counts only for the same request text and for a real change of the draft, also when it was made before `revise`. `FAITHFUL` with a reservation is unreadable.
- Drafting splits lists, lines and Chinese or Japanese sentences into parts, keeps a code block or a table as one, and no longer lets a letter or a short word account for a sentence. `init` checks a contract placed by hand too.
- Panel advice stops after three refused versions with open findings too, no longer repeats after an incorrect verdict without a blocking finding, and goes to the user when the contract declares no writes.
- `revise` keeps undeclared changes that an attempt of a release before 0.4.2.29 left, and more than 1000 untracked bytecode files no longer stop the scope check.
- The contract brief names the workspace, and the advised commands work before the mission directory exists and with another `--mission`.
- Refuse in new strict drafts a `grep` or `not_grep` check that can never pass, because grep cannot read its pattern or its path is a directory.
- Add trials that compare an agent with and without Mission Control on six tasks with hidden tests (`evals/agent_trials/`). `summarize` shows 95% intervals and, with `--phases`, where requests, context and time went; `check-tasks` checks the tasks without an agent.
- `brief --role contract` refuses a second review of a corrected draft before `init`. Advice alone did not stop agents from asking again. A change after `FAITHFUL`, or after an unreadable reply, still gets a new brief.
- `validate` explains that the evidence kind `source` only accepts a web address, and the refusals of `criterion-review` name the way out. Agents had required it for files of the project and could then not finish honestly.

## 0.4.2.29

- `gate` certifies a declared directory, such as one that replaced a file, when every file in it is also a declared write. Each file keeps its own result.
- Count the tests a unittest run passed when skipped subtests outnumber them, and explain the refusal when every test skipped something.
- Look up a draft's `watch` paths in the mission workspace, not in the current directory.
- Read test output line by line at newlines only, so a printed U+0085 no longer breaks a Go census.
- Read the files of an exact validation in parallel when the workspace is on a slow drive. Each file is still read again at every boundary.
- Start fewer git processes in `start`, `verify` and `gate`, which now reads all committed files through one process.
- Print reports as JSON with one line per top-level field, without the nested indentation. The fields are unchanged.
- `gate` no longer certifies work after an undeclared change made during checks that never passed, an attempt that could not be observed before a revision, or a path declared by only one revision in between.
- Checks alone no longer blame a step for files another step declared, and removing the leftover of another step's interrupted attempt is not a change.
- A strict `retry: safe` step that an older release interrupted can be started again, and hints no longer loop when its checks can never pass because no work was done.
- End a running check when the controller receives SIGTERM or SIGHUP, as from a host timeout. It kept running and could overlap the next `verify`. SIGKILL cannot be handled.
- `cache-save` replaces only an existing cache record. It could overwrite the contract, the checkpoint or any other file.
- Refuse in new drafts what exact validation could never verify: paths outside the workspace or inside the mission, directories, and missing tools.
- Refuse a contract too large to read back before creating anything, and a contract that repeats a field, such as `risk`, in one object.
- Untracked `__pycache__` files no longer count as a change during exact validation.
- `service-record` never shortens a longer Retry-After, and `store-publish` always returns the hash of its own content.
- `migrate` writes a contract that `validate` accepts and keeps unknown legacy fields under a `_` name.
- A panel review that lists the same finding twice is recorded instead of refused.
- `status` names `controller-adopt` after an upgrade, as `handoff` does. Hints work for paths that begin with a dash.
- `grep` and `not_grep` checks read a file named `-` instead of the empty standard input.
- Keep the exit code when output cannot be written, print names outside the encoding, and name nested JSON, `VERIFY_TIMEOUT` and malformed stored records instead of failing with a raw error.
- The release archive no longer depends on the builder's umask.
- Correct the WSL, subagent and evidence examples that failed as written.

## 0.4.2.28

- Read all controller modules together when the skill is installed on a slow drive, such as a Windows drive under WSL, and stop searching the skill directory for standard-library modules. Other installations load as before.
- Measure a copy of the skill on another drive with `evals/benchmark.py --install-root`.
- Name the criteria a finished step made ready for review in the next hint, before the next `start`, with the step filled in the evidence reference. Reviews and the following command can share one shell call.
- Add `coverage --compact`: counts for every criterion, detail only for open ones, and every stale step. Hints now point to it.
- Split the mission guide: `mission-guide.md` covers drafting and the new `running-missions.md` is read after `init`.
- Restore a mission with `handoff --compact` alone, without printing the whole checkpoint through `status` first.
- Record strict evidence when checks alone complete a step that was interrupted before its first pass. It could reach `certified` with no red/green label and no scope check.
- Keep undeclared changes of an attempt that ended in `block` or `resume`, also across a revision. The next attempt's snapshot used to hide them.
- Keep a panel finding whose title, key or references are redacted or malformed instead of refusing the whole review.
- Let a `retry: safe` step interrupted before it ever passed start again within its budget.
- Schema 2: record a failed check whatever `effects` holds, and stop advising the schema-3 `recovery` command.
- Judge the whole repository when git is set to `diff.relative=true`. `gate` could certify a commit that also changed files outside the workspace.
- Leave `__pycache__` out of declared directories, so running the tests no longer counts as an implementation. After an upgrade, a step that declares a directory needs its checks run once more.
- Notice a retargeted link and a changed file with a backslash in its name in the scope check, and support a repository's first commit during a step.
- Read `Tests:` lines only, so a Jest run with nothing but `todo` tests no longer counts; accept cargo `should_panic` and doc tests and unusual names of other tests in a census; search the end of a long `red` output too.
- Certify with `core.fileMode=false`, and verify a directory that became a file.
- Name a changed controller, a missing workspace, a source reference and the selected mission's replies directory in the next hint.
- Refuse `--context` outside `start` and `--rationale` with `stop`, which were dropped without a word.
- Keep a fresh `unmet` verdict on unfinished work from showing as stale, list ignored declared files in `brief`, continue an `impact` scan past an unreadable file, and return no `lessons-search` offset that would be refused.
- Count a mutant as caught by the whole suite only if the failing test file also fails alone; a failure left by an earlier test proves nothing.
- Offer reviews only for steps whose evidence is still current, and keep the goal and constraints in `handoff --compact`.

## 0.4.2.27

- Run test files in parallel in `check_all.sh`, and fail if a test did not run.
- Read large checkpoints without copying the earlier parts again.
- Look up all declared paths of a commit in one bounded git listing in `gate`.
- Read the workspace, tools and commit once per coverage report and judge every exact receipt against that reading. Checks still read everything again.
- Share one reading in the stale-step list and in each panel digest too.
- Search `PATH` once per tool name in each reading.
- Recommend exact validation on the last step only, and `handoff --compact` for restoring a mission.
- Leave finished steps out of the compact handoff and add the panel evidence digest and open findings, so a finding can be decided without `status`.
- Run the test file that last caught a mutant first in the mutation check. The whole suite still decides when that file does not catch it.

## 0.4.2.26

- Check each required step receipt once per coverage report and derive handoff advice and completion counts from the same observation.
- Fingerprint executable aliases once per toolchain observation while preserving the search order and fresh checks at every verification boundary.
- Reject missing cited files and changed outputs at review. Require inspection when continuation advice cannot read evidence.
- Validate pending request types, workspace and watch declarations.
- Preserve distinct host observations and reject ambiguous or failed Go events.

## 0.4.2.25

- Bind controlled decisions to individual requests and keep checks-only approvals from authorizing a fresh work attempt.
- Verify parent snapshots at revision initialization and preserve strict history across intermediate revisions.
- Report uncertain durability after publication and distinguish staging failures.
- Explain validation drift, unavailable observations and stale assessments. Fingerprint executable candidates along the search path.
- Record optional combined output digests, byte counts and tail truncation.
- Use the transition hint for continuous work and compact handoff after interruption.

## 0.4.2.24

- Add opt-in validation receipts for workspace content, checks, controller, tools and environment. Compare the verified tree at the Git gate.
- Reconcile expected tests with named outcomes and explicit skips.
- Track review findings through evidence-linked dispositions and history.
- Run fast prerequisites first and reuse eligible, current fast results.
- Accept bounded host provenance with reported, estimated or unknown usage.

## 0.4.2.23

- Require reconciliation after a failed checks-only run under `retry: inspect`. Safe retries stay checks-only and preserve the attempt count.
- Refresh test counts and red/green evidence on revalidation. Changed tests can invalidate an earlier red or base proof.
- Require individual Go test results for counted verification and base proofs.
- Archive a passing goal review when a later panel record blocks approval. The commit gate checks the current enforced panel, including older checkpoints.

## 0.4.2.22

- Flag cited acceptance evidence that changes after finish, even when the mapped steps' verification receipts remain current.
- Treat unknown finding priority or confidence as blocking in an enforced panel.
- Keep advisory validation compatible with schema-2 drafts.
- Reject impossible partial acceptance counts and out-of-range trial counters.
- Require the release manifest to cover each archive member exactly once.

## 0.4.2.21

- Use current acceptance coverage in handoff and evidence audit. Show recorded regression, base-proof and test outcomes alongside open scope and panel status.
- Separate product trial inputs from operator materials. Prepare paired workspaces, require distinct sessions and retained evidence, and summarize independently graded outcomes with missing measurements preserved. Keep legacy behavior review imports readable.
- Base draft advisories on declared evidence kinds and flag source-file writes covered by documentation or configuration exemptions for review.
- Synchronize version references and document the release verification procedure.

## 0.4.2.20

Reduce the instruction and context an agent must load to run a mission. No
controller behavior, exit code, or checkpoint format changes.

- `SKILL.md` is reorganized around three documented paths (small fix, standard, strict) in a new Paths table, each linking to its detail. The controlled-mode approval procedure and other long paragraphs are condensed, with operational detail deferred to `references/agentic-workflow.md`. `SKILL.md` stays under the 13,000-byte limit with no net growth.
- `references/continuation-and-observability.md` gains an advisory "Reduced context loading" section: prefer `handoff --compact` for routine re-orientation, pull detailed `status`/`diagnose` only for exceptions, and open only the reference(s) the active operation needs. It is advisory and changes no exit code, approval, denial, recovery, or budget behavior.

## 0.4.2.19

Fix the mission base a fresh mission inherits, and make contract drafting and
independent review more useful.

- A fresh contract in a reused mission root now captures the current HEAD as its `mission_base` instead of inheriting a stale parent base from `lineage/parent-progress.json`. Only a genuine revision (a contract with a `revision` field) inherits the parent base. This is why `gate` had been rejecting release commits that contained work from an earlier release: it was diffing against the wrong base.
- `validate --advisory` (opt-in; default `validate` and its exit codes are unchanged) reports deterministic structural warnings: `existence_only` (a behavior/integration criterion mapped only to existence checks), `manual_only`, `shared_output`, `duplicate_check`, and `missing_behavior_expectation`. Each names the affected identifiers, the observed condition, and a suggested improvement; legitimate shared checks stay valid.
- The skeptic and reviewer briefs now cover complementary perspectives: the skeptic is the requirement skeptic (missing requirements, unsupported claims, incomplete integration) and the reviewer integrates the user perspective (usable and observable the way the request asked) into the engineering rubric, without an additional subagent. Actionable findings now carry `requirement`, `expected`, `observed`, `impact` and `verification`. Reply parsing, content binding, and the `observe`/`enforce` panel modes are unchanged.

## 0.4.2.18

Make the final result understandable without reconstructing the checkpoint.
Add a shared advisory completion summary to `handoff`, `handoff --compact` and
`evidence-audit`: exit label, goal review status, completed/total steps,
acceptance supported/unmet/unverified/stale counts and evidence limitations.
Missing goal review stays visible and reports remain read-only. Document the
final-response reporting requirements (delivered outcome, verification,
acceptance status, limitations, remaining work) in
`references/agentic-workflow.md`.

## 0.4.2.17

Establish trustworthy agent evaluation. Separate operator and agent trial
materials so reviewer instructions, rubrics and reference answers stay outside
the agent-visible workspace. Introduce a separate product-quality suite with
three reproducible tasks (regression repair, feature implementation,
multi-component service), an anchored 0-4 quality rubric with weighted
dimensions, and per-trial metrics with null-unknown semantics.

## 0.4.2.16

Daedalus shows each fix's test failing with the fix removed and passing with it restored. `prove` does the same for a mission step without touching the workspace.

- `prove --step STEP` copies the repository to a temporary directory and runs the step's tests twice: on the current files, as a control, and with the step's implementation put back as it was at the mission base. A passing control and a failing second run give `red_against_base`; tests that pass both times give `not_red`; a copy that cannot run the tests gives `inconclusive`, never red.
- A current `red_against_base` makes `verify` record `confirmed_against_base` when no red confirms the work, so an implementation that came first no longer needs a note to be confirmed. `verify` also records the result as `base_proof`, `finish` names each `not_red` step, and `gate` labels show it.
- `next_action` suggests `prove` after the work when no red confirms it, and `test-first-note` after a `prove` that did not confirm it. `red` refused after the implementation began now names `prove`.

A review of `prove` found four more problems, now fixed and tested: an implementation path that could not be observed kept a proof current whatever changed; a test command naming the workspace path ran the workspace, not the copy, and could report `not_red` falsely; an environment variable such as `PYTHONPATH` naming the workspace could do the same; and a directory a test made unreadable was left behind in the temporary directory.

Two independent reviews of these changes then found eighteen more problems, each reproduced and now fixed with a test:

- `prove` reused the control's copy for the second run, so Python bytecode the control or the workspace left could load the current implementation and report `not_red` falsely. The second run now gets a fresh copy, and `__pycache__` is never copied.
- `prove` read a declared path inside a submodule as absent and could report `red_against_base` falsely; it now refuses it, and paths git converts on checkout (eol, filters, ident, encoding), whose raw content differs from what the tests saw.
- An editable install, a `.pth` file or `sys.path` naming the workspace could make `prove` report `not_red` falsely; a Python test command's interpreter is now asked where it imports from. The test command check matches whole path components, so `proj-venv` no longer counts as the workspace `proj`.
- `next_action` advised `red` after the implementation began, which red refuses, and `prove` when it could not record, which looped; it now follows whether the implementation changed since the step began. The put-back also refuses a copy replaced by a link.
- A clean filter named in the workspace's git configuration ran on `brief` and on every scope snapshot, since `git diff` against the work tree and `git status` run it. Every git read now empties every configured filter driver, through `GIT_CONFIG_COUNT` so no driver name can escape it.
- `gate` looked up `./app.py` as the tree entry `.`, so a link first in the root tree made it `unverified_symlink`; declared names are now normalized there too.
- `brief` called a linked file "not included for size" and invited the reviewer to read it; links and non-regular files are now listed as not to be followed.
- The environment note could name a stale failure of another step, and named crash signals and the step's own program as the environment; the census missed aliased imports, `getattr`, `__import__`, `multiprocessing` and a second call site; a mutant matched no code; and the file-mode test failed in an extracted release inside another repository.

Daedalus also tells an outage from a failure, and keeps a census of every call site that reaches outside. Both apply here:

- A check that timed out, was killed from outside (hangup, interrupt, kill, termination), returned 126 or 127 or could not start is recorded as the step's `environment_failure`. `verify` says it usually means the environment, and after a `no_progress` stop `next_action` names it, so an agent looks at the service or the timeout before the code. It names only the step whose failures stopped the mission. A crash signal, or a program the step itself writes, is not marked. The stop label is unchanged.
- A new test lists every place the controller starts a process, only `git_read.py` and `processes.py`, and every git subcommand it runs. Diffs must pass `--no-ext-diff`, plus `--no-textconv` unless they list names only, and blobs are read raw. The `scope_check` diff gained `--no-ext-diff` for that rule; a name-only diff runs no driver, so behavior is unchanged.

An outside review reported three release-hygiene problems. Checked against this repository: the executable bits it reported lost were intact here, in git and on disk, so it had probably read a copy that drops file modes; the release archive in the repository root was stale, from an older release; and the recorded test count was correct but did not say how it was counted.

- A new test fails if git stops recording the executable bit of the four tracked scripts, and the existing check covers all four on disk.
- The validation record says test counts are the number `unittest` reports, and why a text count of `def test_` is lower.
- The release archive was rebuilt from this release. The persistent publication lock beside it stays, by design.

The same review flagged two read-only paths in `brief`, both confirmed here:

- `brief` ran `git diff` without `--no-ext-diff --no-textconv`, so a `textconv` or `diff.external` command in the workspace's git configuration ran when a brief was printed, as a reproduction showed. `gate` only lists names and reads blobs, which run neither.
- `brief` read new files with a separate symlink check before reading, and read them whole before applying its size limit. It now opens every path component without following links and checks the size on the open file first.
- Declared paths such as `./src` or `src//a` passed validation but covered nothing, so `gate` refused files they declared. They are now normalized; no path is covered that was not before.

## 0.4.2.15

Four independent reviewers searched the whole controller for bugs, each in one area, and reproduced every finding in a throwaway mission. They found eleven; two of them found the first one separately.

- A stale completed step lost its checks-only revalidation once an approval or `block` came between `start --revalidate` and `verify`: the next `start` spent a new attempt, and with one attempt per step the mission could never finish. The step now stays marked for revalidation until `verify`.
- After a revalidation or a changed evidence file, `next_action` kept suggesting `finish`, which refused. It now suggests the criterion review that went stale.
- `gate` certified a submodule update hidden by `ignore = all`, and any file committed from the mission root. Git diffs now include submodules, and a commit carrying mission-root files is not certified (`mission_root_in_commit`); keep the mission root in `.git/info/exclude`.
- The panel ignored review findings after the fiftieth, so a P0 could pass; a reply with more than 200 findings is now inconclusive. A skeptic vote counts only when the verdict is the last non-blank line.
- `brief` with no declared writes sent the whole workspace's changes, secrets included; it now sends nothing.
- `deno test` and Node's spec reporter are counted, and unittest's expected failures are no longer counted as failures.
- A revision no longer copies its parent's whole lineage into its changes, and `evidence-audit` on a schema-2 mission refuses with a message.

## 0.4.2.14

In a Nestor Plan mode session, the agent sent five explore subagents in parallel, as the skill now suggests; four reported within twelve minutes. The fifth ran `find / -type d -name mogh_auth_client` to locate a Rust crate's source, and on WSL that search crawled the Windows drive for more than half an hour while the plan waited. It was the third session to lose time to a command that never returned, after a `curl` loop and a partial `git` clone. The controller runs no such commands, so this release can only guide the agent.

- `SKILL.md` says never to search the whole filesystem with `find /`, to tell subagents so, and where dependency sources already are.
- The researcher brief and the mission guide say the same, with the source locations for Rust, Go, JavaScript and Python.

## 0.4.2.13

Five MCP servers built in Nestor with Mission Control all reached `done_verified` with a passing goal review, yet a read-only review scored them 3 to 7 out of 10 (mean 5.3): an auto-rollback that never fired, allowlists that could be bypassed, wrong API paths. The agent graded its own work, and its tests ran against mocks that shared its wrong assumptions. The OPNsense session also showed friction: a contract written in the wrong format after long research, `FAIL: file (check 0)` without the path, a loop through recovery refusals, and about 30 messages spent reading the controller's source.

- Verify grades what each check proved: `inspection`, `build_only`, `assertions_executed` or `unknown`. The argv decides the tier and the output only refines it. In strict missions initialized by this release, a `test_first` command that passed but ran no tests, or whose summary could not be read, fails verify. Drafting refuses a `test_first` command that is not a recognized runner unless `test_first.uncounted_reason` says why, and the final report names those steps.
- An optional `acceptance_panel` (`observe` or `enforce`) asks for skeptic votes and a bug review from subagents. `brief --role researcher|tester|skeptic|reviewer` prints a self-contained prompt for Nestor's `subagent` tool; `skeptic-record` and `review-record` parse the reply, bind it to the current content of the declared writes, and count an unreadable reply as inconclusive. In `enforce`, a passing goal review needs a majority of `NOT_REFUTED` votes and no open P0/P1 finding.
- `init` records the controller's fingerprint. If the controller changes mid-mission, commands that change state refuse until `controller-adopt --rationale TEXT` records why. This is a tripwire, not protection.
- New `not_grep` check; new `source` evidence kind with `source:URL` references; `init` and `revise` refuse strict contracts that still hold template text.
- Refusals name the missing path and a similar undeclared file, the exact recovery commands, the current recovery digest and evidence-reference examples. `test-first-note` accepts `--rationale` and `scope-note` accepts `--reason`. A missing mission or contract format points at the template.
- New `references/subagents.md`; `SKILL.md` says only the agent changes mission state and never edits the skill during a mission.

## 0.4.2.12

A real Nestor session on 0.4.2.11 built a Portainer MCP server in about 117 minutes and 45 million tokens, across four mission roots. Three contract mistakes surfaced only at `verify`, after the contract was frozen, and each needed a revision: a check whose `go` had been dropped (`["exit0", "build", "./..."]`), a `watch` on a directory, and a declared `config.example.env` that Nestor's file tool refuses to write. After the third revision every step was redone with `--already-satisfied`, so `gate` refused every file as work from before the mission and could not certify the commit. Drafting also took nine `validate` tries.

- New strict drafts refuse an `exit0` check or `test_first` command whose program is a bare name not on `PATH`, and a `watch` entry that is a directory. Both are heuristics; frozen contracts are not rechecked.
- A revision records the writes of every step a parent mission started, and `gate` no longer refuses those files under a `no_change` step. Files no mission in the chain started are still refused.
- The mission guide shows a filled-in code step and says to name example configuration files without a `.env` suffix.

## 0.4.2.11

A real Nestor session on 0.4.2.10 built a Keycloak MCP server in one mission: 37 minutes and 23.8 million tokens, with the draft contract written inside `.mission/` at minute 4.5 and no refused file writes. `gate` then found a `.gitignore` pattern that hid `cmd/`; after the fix, `start --revalidate` answered only "resume mission first", and `resume` reopened all six steps, so the agent re-verified, re-assessed and re-reviewed everything. `red` had refused its first step because `go.mod` already existed, and the final report again omitted three steps with unconfirmed red/green.

- `start --step ID --revalidate` on a stale step of a `done_verified` mission reopens the mission for that step alone and archives the goal review; `finish` and `goal-review` are needed again. A current step still refuses, and the checkpoint is unchanged on refusal.
- Other step commands on a finished mission explain the three ways forward; a stopped mission names its stop reason.
- After `finish`, `next_action` points a stale step to that command.
- The `red` refusal suggests a first `test_first_exempt` step for files the tests need to compile.
- `finish` and `goal-review` print on stdout which steps have unconfirmed red/green, for the final report.

## 0.4.2.10

A real Nestor session on 0.4.2.9 built a Jenkins MCP server in one mission: about 58 minutes of work and 25.6 million tokens, with `start --revalidate` on two stale steps and a correct restore from `status` after the host stopped mid-step. Nestor's file tools refused the draft contract outside the workspace, so the agent wrote it through Bash, and reading skill files through those tools was refused as well. Three of four code steps ended with unconfirmed red/green, and the final report did not say so.

- The draft contract goes in the mission root, as `.mission/draft-contract.json`, in `SKILL.md`, the short path and the references; a revision draft goes there too. `init` already accepted a draft inside an existing root, and `gate` already excludes the mission root; new regressions cover both.
- `SKILL.md` says to read skill files with `cat` through Bash.
- After a passing goal review, `next_action` names the steps whose red/green is unconfirmed, and `SKILL.md` asks the final report to name them and say why.

## 0.4.2.9

A real Nestor session on 0.4.2.8 built an MCP server in one mission, using `start --revalidate` on the three steps `finish` named as stale: 85 minutes and 33 million tokens, against 4 hours and 48 million for the earlier app on 0.4.2.7, a different and smaller task. About 15 minutes went to refusals that did not say what was missing, and the agent read the controller's source to recover. To pass `gate` it also dropped `.gitignore` from the commit.

- `validate` names the step and the allowed `network` values, and says when `reversible` is not a boolean.
- `criterion-review` names the missing `--evidence-kind`, the mapped steps not completed, and a missing `--evidence-ref`.
- The `gate` `outside_scope` detail says not to drop a needed file, and how to certify it.
- `SKILL.md` and the references say to create no project file before `start`, to declare files such as `.gitignore` in the step that creates them, and never to remove a file to make `gate` pass.
- Not changed: the agent also edited a file during its final review step. The scope check caught it, and the agent recorded a scope note and revalidated.

## 0.4.2.8

A real Nestor session built a ten-step desktop app with the skill named. Later steps changed files that earlier steps had declared, so those receipts went stale and `finish` refused without saying why. The only way to refresh one was `stop` and `resume`, which reopens every step. The agent read the controller's source, published three revisions and passed a fourth mission by declaring no writes for the scaffold step and copying earlier manual verdicts.

- `start --step ID --revalidate` reopens one completed schema-3 step whose receipt is stale, for checks only. It spends no attempt, leaves other steps completed, and is refused while another step is active or when the receipt is current.
- `finish`, the `criterion-review` refusal and `next_action` name the stale steps and that command.
- A failed `init --contract` creates no mission directory. Before, it left a directory holding only `.lock`, which then blocked `revise` into it, and the agent deleted it.
- `init` refuses a declared write or watch inside the mission directory, because the controller changes those files.
- `SKILL.md` and the references say that mission setup is not a step, that whole project or build directories make poor writes, that changes after `finish` need a new mission, and that manual verdicts are not copied.
- Not changed: the session also found two acceptance gaps after its goal review passed and fixed them outside any mission. No controller check can show that a manual verdict was inspected.

## 0.4.2.7

No behavior change. Removes a leftover line in `AGENTS.md` that contradicted bumping the version with every change.

## 0.4.2.6

No behavior change. Records the real Nestor run on 0.4.2.5, and every committed change now gets its own version, so an installed number identifies its content.

## 0.4.2.5

The host resends `SKILL.md` with every model call, so its size is paid for repeatedly on small tasks.

- `SKILL.md` shrinks from about 20 KB to about 11 KB. Drafting, running, learning, store and install detail moves to `references/mission-guide.md`, which a larger mission reads first. Activation, the short path, approval rules, recovery limits and the final goal review stay in `SKILL.md`.
- The effect on tokens has not been measured in a real session.

## 0.4.2.4

In a real Nestor session, `red` refused the import error of a new function against the small-fix template's `failure_matches`. The agent deleted `.mission`, started over and did not report it.

- The small-fix template no longer sets `failure_matches`, so that red records `exit_only`.
- The `red` refusal names the ways forward and says not to delete the mission directory.
- The skill forbids deleting the mission root and asks for every refusal in the final message. This is an instruction: nothing can detect a deleted mission afterwards.
- The `test_paths` refusal says that an existing test also belongs in `effects.writes`.

## 0.4.2.3

In a real Nestor session, an agent committed work with no mission, was stopped by the pre-push hook, then started a mission on that commit and recorded it as already satisfied. `gate` certified it and the push passed, without `--no-verify`.

- `gate --commit SHA --remote-sha SHA` refuses a push carrying the mission's base or earlier commits. The pre-push hook passes the flag, so existing copies of the hook need replacing. A first push, with no remote-tracking refs, cannot tell earlier commits apart.
- `gate --commit` refuses a path that a `no_change` step claims was already satisfied but that differs from the base, which covers uncommitted work from before the mission.

## 0.4.2.2

A real Nestor session under time pressure loaded the skill and then skipped the mission, citing the small size of the task.

- The description and activation rule say that a user naming the skill requires a mission however small or urgent, and that an agent declining must say so before the first project change. This is an instruction, not enforcement.
- New short path in `SKILL.md` and `templates/small-fix-contract.json`, tested from red to a certified commit, so one small change needs no further reading.
- The skill and WSL guide say to convert a Windows skill path with `wslpath` and never to search with `find /`, which took about 21 minutes on a real run.

## 0.4.2.1

Findings from real Nestor trials in strict missions.

- `validate` and new-contract `init` refuse a check that exactly repeats a step's external action or declared outside-effect command. Frozen contracts are not rechecked.
- After a passing goal review, the advisory note names `gate --commit SHA` before any push. The action and its argv are unchanged.
- The skill and strict discipline reference state that a push belongs outside the mission, and that `test_paths` stays inside `effects.writes`.

## 0.4.2

Add optional `discipline: strict` in schema 3, enabled in the template. Contracts without it keep their behavior, and frozen contracts are not upgraded.

- `verify` refuses a step whose declared writes never changed, and `--already-satisfied` records a valid no-change outcome.
- `red` and `test-first-note` record red/green evidence. A match is evidence, not proof, and nothing asks for work to be undone.
- Git-based observation of changes outside declared writes, with unverified ownership, and `scope-note` for recorded statements.
- Read-only `gate --commit` and an optional pre-push hook template. These are not a sandbox and do not show who wrote a commit.
- `manual_only` makes a step without automated checks explicit, and its result is labelled as agent assessment.
- New development method and strict discipline references, a review brief and strict trial cases.

## 0.4.1

- Report `next_action` in `status`, `handoff` and `diagnose`, and print it on stderr after transitions. It is advisory.
- State that an empty, dismissed or ambiguous reply is not approval, and that rationales use the user's words verbatim.

## 0.4.0

Requires Python 3.11 and refuses unknown fields in new drafts. Added the `applied_incorrect` recovery resolution, metadata receipts for larger outputs and directories, step `verify_timeout` and `goal_review_status`. Reports stay read-only and usable during `verify`, and only `init` creates a mission directory. Refusals commit only when state changes, `start` archives evidence, and unexpected exceptions map to exit 2. Stored evidence is validated, a mission root inside a declared output is refused, and resuming `human_abort` needs a rationale. Added executable wrappers, a split command reference, random lifecycle tests, a mutation check, a benchmark and `evals/check_all.sh`. No supported pre-tool host hook exists, so no adapter is enabled.

## 0.3.x

- 0.3.3: modular packaging, optional schema-3 `allowed_paths`, protected cache publication, compact handoff, traceability and reproducible packages.
- 0.3.2: behavioral baseline, optional evidence kinds, `evidence-audit`, `diagnose`, lesson audit and scope-bound analysis caching.
- 0.3.1: verification-time receipts, hardened locks, `metrics`, `handoff`, `lessons-search`, process-group cleanup, state limits and `impact`.
- 0.3: schema 3 with acceptance IDs, recovery reports, watched inputs, declared effects, linked revisions and an atomic hash-linked journal.

## 0.2

Opt-in controlled mode with risk and approval flags, reviewable command declarations, digest-bound approvals and nonretrying denials. Autonomous stayed the default, on schema 2.
