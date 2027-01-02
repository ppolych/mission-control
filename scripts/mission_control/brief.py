"""Self-contained prompts for Nestor's subagent tool. Read-only: a brief changes nothing.

A subagent sees nothing of the conversation, so the brief carries the mission, the criteria and
the work itself, never the parent agent's conclusions. The work is the git diff since the mission
began plus the declared files git does not track yet, bounded; the brief says what it left out.
"""

ROLES = ('researcher', 'tester', 'skeptic', 'reviewer', 'worker')  # and 'contract', in request_text.py
DIFF_BYTES = 60 * 1024
MAX_IGNORED = 20
# The agent that asked reads each reply and writes it to a file again, so every word of it is paid three times.
LENGTH = 'Check as thoroughly as you need, but keep the reply short: {}At most 60 words for each problem, without a summary of the work. '
RUBRIC = """Flag a finding only when all hold: it is a discrete, actionable bug introduced by this work, or one
in code this work relies on that breaks a rule of the request or its documents; it would affect
correctness, security, data or the stated requirements; it does not rest on unstated assumptions; and you can name
the inputs or conditions that trigger it in the described use, and the code that is provably affected. Do not flag style, naming,
missing comments or speculative risks. Priority: 0 drop everything, 1 urgent, 2 normal, 3 low. Use 0 or 1 only for
a bug that breaks the requested behavior or security."""
REVIEW_SCHEMA = """{"findings": [{"title": "[P1] short statement", "body": "why, and when it happens",
  "requirement": "the acceptance criterion or requirement this finding breaks",
  "expected": "the behavior the requirement demands",
  "observed": "what the work actually does",
  "impact": "the user-visible or safety consequence",
  "verification": "how to confirm it (command, test, or reproducible input)",
  "priority": 1, "confidence_score": 0.8, "location": "path:line"}],
 "overall_correctness": "patch is correct" or "patch is incorrect",
 "overall_explanation": "one sentence"}"""


def criteria_text(contract, ids=None):
    items = [item for item in contract.get('acceptance', []) if ids is None or item['id'] in ids]
    return '\n'.join('- ' + item['id'] + ': ' + item.get('description', item.get('statement', ''))
                     + (' (evidence: ' + ', '.join(item['evidence_kinds']) + ')' if item.get('evidence_kinds') else '')
                     for item in items) or '- (no acceptance criteria declared)'


def checks_text(contract, state, prefix=''):
    lines = []
    for step in contract['steps']:
        for index, check in enumerate(step['verify']):
            if not isinstance(check, list):
                continue
            evidence = [e for e in state['steps'].get(step['id'], {}).get('evidence', []) if e.get('check') == index]
            result = 'not run' if not evidence else ('passed' if evidence[-1]['code'] == 0 else 'failed')
            grade = evidence[-1].get('grade', {}) if evidence else {}
            counted = ', ' + str(grade['passed']) + ' ' + grade['unit'] + ' passed' if 'passed' in grade else ''
            lines.append('- ' + prefix + step['id'] + ':' + str(index) + ' ' + ' '.join(check) + ' -> ' + result + counted)
    return '\n'.join(lines) or '- (no automated checks)'


def read_new_file(workspace, name, limit):
    """A declared file's bytes, or None when it is not a regular file reached without links, or exceeds limit.

    Every path component is opened without following links, and the size is checked on the open file before
    reading, so a file swapped for a link, or a huge file, never reaches the brief."""
    import os
    import stat
    from pathlib import Path
    from .fsio import open_directory_chain
    directory = fd = None
    try:
        parts = Path(name).parts
        directory = open_directory_chain(workspace, parts[:-1])
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        data = os.read(fd, limit + 1)
        return None if len(data) > limit else data
    except (OSError, ValueError):
        return None
    finally:
        for handle in (fd, directory):
            if handle is not None:
                os.close(handle)


def is_plain_file(workspace, name):
    """Whether name is a regular file reached without following a link in any component."""
    import os
    import stat
    from pathlib import Path
    from .fsio import open_directory_chain
    directory = None
    try:
        parts = Path(name).parts
        directory = open_directory_chain(workspace, parts[:-1])
        return stat.S_ISREG(os.stat(parts[-1], dir_fd=directory, follow_symlinks=False).st_mode)
    except (OSError, ValueError):
        return False
    finally:
        if directory is not None:
            os.close(directory)


def work_text(contract, state):
    """The change since the mission began, bounded; names what it omits instead of cutting silently."""
    from pathlib import Path
    from .git_read import GitError, null_separated, run_git
    workspace = state['workspace']
    base = state.get('mission_base', {})
    writes = sorted({name for step in contract['steps'] for name in step['effects']['writes']})
    if not writes:
        # An empty pathspec would mean the whole repository, secrets included; the panel judges declared files only.
        return '(the contract declares no files to write, so there is no work to show)'
    parts, omitted, unsafe, size = [], [], [], 0
    try:
        if base.get('status') == 'commit':
            # Repository configuration can name a textconv or external diff command; a read-only brief runs neither.
            diff = run_git(workspace, 'diff', '--no-color', '--no-ext-diff', '--no-textconv', base['commit'], '--',
                           *writes, literal=True).stdout
            # Cut before decoding: one character can take several bytes.
            parts.append(diff[:DIFF_BYTES].decode('utf-8', 'ignore' if len(diff) > DIFF_BYTES else 'replace'))
            size = len(diff)
        untracked = set(null_separated(run_git(workspace, 'ls-files', '-z', '--others', '--exclude-standard', '--', *writes)))
        ignored = null_separated(run_git(workspace, 'ls-files', '-z', '--others', '--ignored', '--exclude-standard', '--', *writes))
    except GitError as error:
        return '(the diff is unavailable: ' + str(error) + '; read the declared files: ' + ', '.join(writes) + ')'
    if base.get('status') != 'commit':
        untracked |= {name for name in writes if (Path(workspace) / name).is_file()}
    for name in sorted(untracked):
        content = read_new_file(workspace, name, DIFF_BYTES - size)
        if content is None:
            (omitted if is_plain_file(workspace, name) else unsafe).append(name)
            continue
        size += len(content)
        parts.append('new file ' + name + '\n' + content.decode('utf-8', 'replace'))
    if size > DIFF_BYTES and parts:
        parts[0] += '\n[diff cut at ' + str(DIFF_BYTES) + ' bytes]'
    note = '\nNot included for size; read them yourself: ' + ', '.join(omitted) if omitted else ''
    ignored = sorted(set(ignored) - untracked)
    if ignored:
        note += '\nNot included because git ignores them; read them yourself: ' + ', '.join(ignored[:MAX_IGNORED])
        note += ' and ' + str(len(ignored) - MAX_IGNORED) + ' more' if len(ignored) > MAX_IGNORED else ''
    if unsafe:
        note += ('\nNot included because they are links or not regular files; do not follow them: ' + ', '.join(unsafe))
    return ('\n'.join(parts) or '(no changes found in the declared files)') + note


def request_block(contract):
    if 'request' not in contract:
        return ''
    from .request_text import block
    return block(contract)


def header(contract, state, role):
    return ('You are an independent ' + role + ' for a software mission. You see nothing of the conversation that '
            'produced it, and you cannot ask questions. Do not edit any file.\n\nWorkspace: ' + state['workspace']
            + '\nMission: ' + contract['mission'] + '\n\n' + request_block(contract) + 'Acceptance criteria:\n' + criteria_text(contract) + '\n')


# A diff shows what changed, so neither the author nor the judges looked at old code that the work relies on.
EVERY_CASE = ('Where the request or a document it names states a rule for every case, such as every call or every kind of input, list the places in '
              'this work\'s path where it applies, also in code that the work uses and did not change, because the diff does not show that code. Check '
              'each one. A criterion that names only some of them does not limit the rule. Take one failure at a time: two independent failures '
              'together, such as a cleanup that fails after an error, are a gap only where the request says what happens then. ')


def ticket_text(contract, state, form):
    from .panel_rounds import ticket
    name = ticket(contract, state)
    return form.replace('NAME', name) if name else ''


def unchanged_text(state):
    """How to check what had to stay the same; tests written with the change rarely compare it with the old code."""
    base = state.get('mission_base', {})
    if base.get('status') != 'commit':
        return ''
    return ('For everything that was asked to stay as it is, such as an order, a format or existing callers, compare the old code '
            'with the new one: `git show ' + base['commit'][:12] + ':./PATH` prints a file from before the work. Think of an ordinary input '
            'where the change could show, for example mixed kinds of data in one list, and work out both results. ')


def skeptic(contract, state):
    return (header(contract, state, 'skeptic') + '\nChecks the controller ran:\n' + checks_text(contract, state)
            + '\n\nThe work:\n```\n' + work_text(contract, state) + '\n```\n\n'
            'You are the requirement skeptic. Judge the work against what was asked, not against its description. '
            'Look only for: a criterion the work does not satisfy; a claim the work makes that its own output does not '
            'support; or an integration the work leaves incomplete (a criterion met in isolation but not end to end). '
            + EVERY_CASE + unchanged_text(state) +
            'Do not flag style, naming, missing comments, or improvements beyond what was asked. Refute when you can name '
            'the demand in its own words, a case it covers, what should happen and what the work does instead. The case must be '
            'able to happen in the use that was described, or be named by the demand. Contrived values, limits nobody set and '
            'cases that no demand covers are no gaps: leave them out. '
            + LENGTH.format('If you do not refute, one or two sentences on what you checked are enough. ')
            + ticket_text(contract, state, 'Then repeat this line, which names the version you judged:\nWORK: NAME\n')
            + 'End your reply with exactly one of these lines, and add nothing after NOT_REFUTED:\n'
            'VERDICT: NOT_REFUTED\nVERDICT: REFUTED - <the criterion that is not met, and why>\n')


USER_PERSPECTIVE = """Also judge the work from the user's side, as a second lens on the same findings, not a new role:
is the delivered behavior usable and observable the way the request asked, and is it documented well enough to be used?
A finding under this lens is still a discrete, actionable defect by the rubric above (for example a required behavior that
works but is unreachable or undocumented), never a general complaint about the product."""


def reviewer(contract, state):
    schema, checks = REVIEW_SCHEMA, ''
    if contract.get('acceptance_panel', {}).get('lifecycle'):
        schema = schema.replace('"title":', '"finding_id": "stable-label", "evidence_refs": ["check:STEP:INDEX"], "title":')
        checks = '\nChecks you can cite in evidence_refs, with their results:\n' + checks_text(contract, state, 'check:') + '\n'
    named = ticket_text(contract, state, '{"work": "NAME",\n ')
    schema = named + schema[1:] if named else schema
    from .panel_rounds import earlier_findings
    earlier = earlier_findings(contract, state)
    known = ('Earlier reviewers reported these problems in an earlier version. Check each one first, and report it again under '
             'the same title if it is still there:\n- ' + '\n- '.join(earlier) + '\n\n') if earlier else ''
    return (header(contract, state, 'bug reviewer') + checks + '\nThe work:\n```\n' + work_text(contract, state) + '\n```\n\n' + known
            + RUBRIC + '\n' + EVERY_CASE + '\n\n' + USER_PERSPECTIVE + '\n\n'
            'For each finding, name the requirement it breaks, the affected artifact, the expected and observed behavior, '
            'its impact, and how to verify it, using the fields below. Keep each field to one short sentence, two for body.\n\n'
            'Reply with only this JSON, no prose around it:\n' + schema + '\n')


def researcher(contract, state, topic):
    return (header(contract, state, 'researcher') + '\nFind authoritative facts about: '
            + (topic or 'the external APIs, formats and tools this mission depends on') + '\n\n'
            'Use official documentation, published specifications such as OpenAPI files, and upstream source code or '
            'tests. Avoid blogs and answers from memory. Keep each command short, and stop a download or clone that '
            'does not finish. Never search the whole filesystem with find /: on WSL it crawls the Windows drive for hours. '
            'Dependency sources are already local: ~/.cargo/registry/src for Rust, ~/go/pkg/mod for Go, node_modules for '
            'JavaScript and site-packages for Python. Report each fact on its own line as:\nFACT: <the fact> | SOURCE: <URL or upstream path>\n'
            'Mark anything you could not confirm from a source as UNCONFIRMED.\n')


def tester(contract, state, step):
    from .test_first import implementation_paths
    value = step.get('test_first')
    if not value:
        raise ValueError('brief --role tester needs a step that declares test_first')
    ids = step.get('acceptance_refs', [])
    return ('You write tests for one step of a software mission, before its implementation exists. You see nothing of '
            'the conversation and cannot ask questions.\n\nWorkspace: ' + state['workspace'] + '\nMission: '
            + contract['mission'] + '\nStep ' + step['id'] + ': ' + step.get('description', '') + '\n\n' + request_block(contract) + 'Criteria:\n'
            + criteria_text(contract, ids) + '\n\nWrite only these test files: ' + ', '.join(value['test_paths'])
            + '\nDo not open these implementation files: ' + ', '.join(implementation_paths(step))
            + '\nThe tests run with: ' + ' '.join(value['command']) + '\n\nBase expected values and API shapes on the '
            'criteria and on official sources, never on how the code happens to work. Each test must fail until the '
            'step is implemented. Report the files you wrote and what each test checks.\n')


def last_failures(step, entry):
    """Failed checks of the latest attempt that ran any; start moves them into the history."""
    attempts = [entry.get('evidence', [])] + [row.get('evidence', []) for row in reversed(entry.get('history', []))]
    rows = next((rows for rows in attempts if rows), [])
    return [step['id'] + ':' + str(row['check']) + ' ' + ' '.join(step['verify'][row['check']]) + ' -> exit code ' + str(row['code'])
            for row in rows if row.get('code') and isinstance(step['verify'][row['check']], list)]


def worker(contract, state, step):
    entry = state['steps'].get(step['id'], {})
    if entry.get('status') != 'in_progress':
        from .recovery import step_flag
        raise ValueError('brief --role worker is for the active step; run start' + step_flag(step['id']) + ' first')
    effects = step.get('effects', {})
    failures = last_failures(step, entry)
    checks = [' '.join(check) for check in step['verify'] if isinstance(check, list)]
    return ('You do one step of a software mission. You see nothing of the conversation and cannot ask questions.\n\nWorkspace: '
            + state['workspace'] + '\nMission: ' + contract['mission'] + '\nStep ' + step['id'] + ': ' + step.get('description', '')
            + '\n\n' + request_block(contract) + 'Criteria:\n' + criteria_text(contract, step.get('acceptance_refs', []))
            + '\n\nChange only these files: ' + (', '.join(effects.get('writes', [])) or '(none)')
            + '\nRead first: ' + (', '.join(effects.get('reads', [])) or '(nothing declared)')
            + '\nThe step is checked with:\n- ' + ('\n- '.join(checks) or '(no automated checks)')
            + ('\n\nThe latest attempt failed these checks:\n- ' + '\n- '.join(failures) if failures else '')
            + '\n\nThe work so far, which you keep and continue:\n```\n' + work_text(contract, state) + '\n```\n\n'
            'Never run mission.py, commit, or undo work you did not write. Run the checks yourself before you answer. '
            'Report what you changed, what you ran and its result, and anything you doubt. End with exactly one line:\n'
            'RESULT: DONE\nRESULT: PARTIAL - <what is left>\nRESULT: BLOCKED - <information, scope or environment: what is missing>\n')


def brief(contract, state, args):
    from .discipline import is_strict
    from .transitions import find_step
    role = args.role
    if role not in ROLES:
        raise ValueError('brief requires --role ' + '|'.join(ROLES))
    if not is_strict(contract):
        raise ValueError('brief requires discipline: strict')
    if role == 'tester':
        if not args.step:
            raise ValueError('brief --role tester requires --step')
        return tester(contract, state, find_step(contract, args.step))
    if role == 'worker':
        if not args.step:
            raise ValueError('brief --role worker requires --step')
        return worker(contract, state, find_step(contract, args.step))
    if role == 'researcher':
        return researcher(contract, state, ' '.join(args.query or []))
    return skeptic(contract, state) if role == 'skeptic' else reviewer(contract, state)
