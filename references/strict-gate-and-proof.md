# The commit gate and prove in detail

## Contents

- How prove works
- Commit gate
- Optional pre-push hook

Read this when `prove` is inconclusive, `gate` gives a reason you do not know, or you install the pre-push hook. The rules for
running a strict mission are in `references/strict-discipline.md`.

## How prove works

`prove --step STEP`, on the active step after the work, or on a verified step whose red/green is `unconfirmed`:

1. It copies the repository's current files, tracked and untracked but not ignored, to a temporary directory
   outside the workspace. `.git`, the mission directory and `__pycache__` bytecode are left out, links are copied
   as links, and a repository over 100,000 files or 1 GB is not copied.
2. It runs the `test_first` command there on the current files. This control must pass, with counted tests where
   `verify` counts them; otherwise the copy cannot run the tests and the result is `inconclusive`.
3. In a second, fresh copy, so nothing the control left behind is reused, it puts the step's implementation
   paths back as they were at the mission base, removing those that did not exist then, keeps the test files as
   they are now, and runs the command again. A path inside a submodule at the base, or one git converts on
   checkout (an `eol=crlf`, `filter`, `ident` or `working-tree-encoding` attribute, or `core.autocrlf`), cannot be
   put back byte for byte, so the result is `inconclusive`.

It spends no attempt and records digests of the test and implementation files, never output. Only a proof of
the current files counts: any later change to them makes it stale. `verify` records a current result as
`base_proof` and a current `red_against_base` as `confirmed_against_base` when no red confirms the work. A current
`not_red` or `inconclusive` still needs `test-first-note` or a new `prove`, and `finish` names each `not_red` step.

A test command that names the workspace path, as a whole path component, would run the workspace instead of the
copy, so it is `inconclusive` before anything runs. A `not_red` result is recorded as `inconclusive` when the tests
may have read the workspace: an environment variable other than `PWD` names it, such as a `PYTHONPATH` entry, or,
for a Python command, the interpreter's `sys.path`, a `.pth` file or an editable install (`pip install -e`) does.
An implementation path that cannot be observed, such as a directory over the observation limit, is `inconclusive`
too, because a proof could not tell when it changes.

The copy has no ignored files except the declared tests, so tests that need `node_modules`, a `.venv` inside the workspace or local
configuration are `inconclusive`, not red. So is a run without the implementation that ran no tests. Build output is not copied either, so a Rust build starts from scratch
within the step's `verify_timeout`. The base is the mission's starting commit: when an earlier step of the
mission changed the same implementation files, its changes are put back too. Uncommitted changes from before the
mission are not part of the base.

## Commit gate

`gate --commit SHA` is read-only. Exit 0 needs all of:

1. `done_verified`, a passing goal review, current coverage, a satisfied panel when enforced and no open scope observation.
2. A completed scope check for every step.
3. Every declared write passes the artifact table.
4. The commit passes the range table.
5. Each optional exact validation receipt is current and its verified workspace tree matches the target commit.

Git reads ignore replacement objects. A pre-commit receipt records the starting HEAD and observed
content. A later commit can qualify when its raw tree matches that content and all other checks pass.

Otherwise it exits 1 with a reason per item, so later changes or commits are never certified silently.
No mission exits 1. A corrupt checkpoint, an unknown commit or a missing base object exits 2.

**Scope unavailable.** When a step's scope check did not complete, the report says
`scope_check: {"status": "not_performed"}` with the step and reason, never `passed`. With `--commit` that is
exit 1. Without `--commit`, for example outside git, the result is `mission_state_only`, `certified` stays
false, and commit content and range are listed as not evaluated.

Receipts hold a sha256 only for regular files up to 1 MiB. A directory receipt is a metadata manifest, and a
large file keeps only size and times, so neither can prove content.

| Receipt | In the commit | Result | Passes |
|---|---|---|---|
| sha256 | Same content and executable bit | `content_match` | Yes |
| sha256 | Different; git filters or line endings can also cause this | `content_mismatch` | No |
| sha256 | Blob over the limit | `unverified_oversized` | No |
| Large-file metadata | Anything | `unverified_metadata_only` | No |
| Directory manifest | Every file in it is also a declared write | `files_declared` | Yes; each file still has its own result |
| Directory manifest | Anything else | `unverified_directory` | No; declare its files, or `uncommitted` |
| Absent | Absent | `deletion_match` | Yes |
| Absent | Present | `content_mismatch` | No |
| Present | Absent, untracked | `not_in_commit` | No |
| Present | Absent, ignored | `ignored_not_in_commit` | No |
| Any | Symlink or gitlink, including in a parent path; never followed | `unverified_symlink`, `unverified_gitlink` | No |
| Missing or unavailable | Anything | `missing_receipt` | No |
| Declared `uncommitted` | Absent | `out_of_commit_not_certified` | Yes, reported as not certified |
| Declared `uncommitted` | Present | `unexpected_in_commit` | No |

When several steps write a path, the latest receipt decides.

The range is judged from the base recorded at `init`. With `--remote-sha`, which the hook passes, `gate` also
refuses a push carrying the base or earlier commits, because that work predates the mission. Without the flag it
does not look at the remote, so a person or script running `gate --commit` alone does not get this check.

| Case | Behavior |
|---|---|
| Paths changed since the base | All must be declared writes, otherwise `outside_scope`. Never drop a needed file, such as `.gitignore`, to pass: report the result as not certified, or declare the path through `revise` |
| Files under the mission root in the commit | `mission_root_in_commit`: no receipt covers them; keep the mission root out of commits, for example in `.git/info/exclude` |
| Base is not an ancestor, as after a rebase | `base_not_ancestor`, with no fallback to a merge base |
| Base object missing, as in a shallow clone | Exit 2 |
| No recorded base | `no_base` |
| A `no_change` step's write differs from the base, as for uncommitted work from before the mission | `no_change_step_changed_path` |
| With `--remote-sha`: the base is not on the remote | `commits_before_mission`, even for an old unrelated commit |
| With `--remote-sha`: that commit is not available locally | `remote_commit_unknown` |
| With `--remote-sha`: first push, with no remote-tracking refs | Allowed, except `no_change_step_changed_path`. Earlier commits cannot be told apart here |
| Repository had no commits at `init` | Compared with the empty tree |
| Merge commit | Same rule on the final tree; bringing in other paths is `outside_scope` |
| Annotated tag | Its commit is judged; a tag of anything else is `not_a_commit` |

A revision keeps its parent's base and unresolved observations.

**What it does not certify.** It does not rerun checks. It does not judge quality. A local mission does not
prove who wrote a commit: a commit by someone else with the same content in declared paths passes, because
content is certified, not authorship.

Keep the push outside the mission, because `gate` needs a finished mission: `finish`, `goal-review`, commit,
`gate --commit SHA`, then push only on exit 0. A commit made before `finish` can still pass, but a push inside
a step happens before anything can be gated.

## Optional pre-push hook

Copy `templates/pre-push-gate.sh` to `.git/hooks/pre-push` by hand, and set `MISSION_PY`, plus `MISSION_DIR` if
it is not `.mission`. It is never installed automatically. Every push in that repository then needs a matching
mission, so use it only where that is wanted.

| Case | Behavior |
|---|---|
| Several refs | Each is judged; one failure stops the whole push |
| New branch | Judged normally |
| Force push | The new commit is judged; a warning says replaced commits are not evaluated |
| Deleting a ref | Allowed with a message; there is no content to certify |

`--no-verify` or editing the hook bypasses it. It is not a sandbox. A server has no access to the local
`.mission` state or artifacts, so this does not work as a server-side hook; that would need a separate design
for publishing evidence.
