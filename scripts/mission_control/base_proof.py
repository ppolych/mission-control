"""Show that a step's tests fail without its implementation, in temporary copies; the workspace is never changed.

Each copy holds the repository's current files: tracked and untracked, not ignored, without .git or the mission
directory (base_copy.py). The test command runs twice, each time in a fresh copy, so nothing the first run leaves,
such as bytecode or build output, reaches the second. The first run, on the current files, is a control: it shows a
copy can run the tests at all. The second runs with the step's implementation paths put back as they were at the
mission base and its test files kept as they are now. Only a passing control followed by a failing second run is a
proof; anything else is recorded as not_red or inconclusive, never as red.
"""
import os
import re
from pathlib import Path

from .base_copy import Unavailable, inside, keep_tests_current, make_copy, put_back

RESULTS = ('red_against_base', 'not_red', 'inconclusive')
PYTHON_PROBE = ("import json, site, sys\n"
                "dirs = list(getattr(site, 'getsitepackages', lambda: [])()) + [site.getusersitepackages()]\n"
                "print(json.dumps({'path': sys.path, 'site': dirs}))")
MAX_SITE_FILES = 500
MAX_SITE_FILE_BYTES = 256 * 1024


def run_tests(command, cwd, limit, pattern):
    """One run of the test command: its status, grade and whether the output matched failure_matches."""
    import re
    import subprocess
    from .checks import run_captured
    from .test_first import NOT_RUNNABLE_STATUSES
    from .validation_tier import grade
    try:
        status, output = run_captured(command, cwd, limit)
    except subprocess.TimeoutExpired:
        return {'exit_status': None, 'error': 'timed out after ' + format(limit, 'g') + 's'}
    except OSError as error:
        return {'exit_status': None, 'error': 'could not run: ' + type(error).__name__}
    run = {'exit_status': status, 'grade': grade(['exit0', *command], output, require_tests=True)}
    if status < 0 or status in NOT_RUNNABLE_STATUSES:
        run['error'] = 'did not reach a test result (status ' + str(status) + ')'
    if pattern is not None:
        run['failure_match'] = 'matched' if re.search(pattern, output) else 'not_matched'
    return run


def control_problem(control, counted):
    """Why the control run shows the copy cannot run the tests, or None when it passed as required."""
    from .validation_tier import ASSERTIONS
    if control.get('error') or control['exit_status'] != 0:
        return ('the tests did not pass in the copy with the current files ('
                + (control.get('error') or 'exit ' + str(control['exit_status'])) + '); the copy has no ignored files such '
                'as node_modules, .venv or build output, so tests that need them cannot run there')
    if counted and control['grade']['tier'] != ASSERTIONS:
        return 'the control run in the copy executed no counted tests'
    return None


def judge(control, without, counted):
    """The result and its reason from the two runs."""
    from .validation_tier import ASSERTIONS, ran_nothing
    problem = control_problem(control, counted)
    if problem:
        return 'inconclusive', problem
    if without.get('error'):
        return 'inconclusive', 'the run without the implementation ' + without['error']
    if ran_nothing(without['grade']):
        return 'inconclusive', 'the run without the implementation ran no tests, so nothing failed there'
    if without['exit_status'] == 0:
        if counted and without['grade']['tier'] != ASSERTIONS:
            return 'inconclusive', 'the run without the implementation executed no counted tests'
        return 'not_red', ('the tests also pass without the implementation, so they do not show that it works; '
                           'make them check what the implementation adds')
    if without.get('failure_match') == 'not_matched':
        return 'inconclusive', 'the tests failed without the implementation, but not as failure_matches describes'
    return 'red_against_base', 'the tests pass with the implementation and fail without it'


def names_a_place(value, places):
    """Whether an environment value, or one item of a path list in it, is one of places or inside one."""
    items = value.split(os.pathsep)
    return any(item == place or item.startswith(place.rstrip('/') + '/') for item in items for place in places)


def argument_names_a_place(arg, places):
    """Like names_a_place for one argv element, also after an option's '=': '--dir=/ws/src' names /ws."""
    return names_a_place(arg, places) or ('=' in arg and names_a_place(arg.split('=', 1)[1], places))


def text_names_a_place(text, places):
    return any(re.search(re.escape(place.rstrip('/')) + r'(?=[/\'"\s]|$)', text, re.M) for place in places)


def python_interpreter(command):
    """The interpreter a Python test command runs, from its argv or a pytest script's first line, or None."""
    import shutil
    from .validation_tier import PYTHONS, program_name
    program = program_name(command)
    if program in PYTHONS or re.fullmatch(r'python3\.\d+', program):
        return command[0]
    if program not in ('pytest', 'py.test'):
        return None
    found = command[0] if '/' in command[0] else shutil.which(command[0])
    try:
        with open(found, 'rb') as script:
            line = script.readline(4096).decode('utf-8', 'replace')
    except (OSError, TypeError):
        return None
    words = line[2:].split() if line.startswith('#!') else []
    return (words[1] if len(words) > 1 and words[0].endswith('/env') else words[0]) if words else None


def python_reads_workspace(command, cwd, places):
    """Where a Python test command's interpreter would import the workspace from: sys.path, .pth or editable files."""
    import json
    import subprocess
    from .checks import run_captured
    interpreter = python_interpreter(command)
    if not interpreter:
        return []
    try:
        status, output = run_captured([interpreter, '-c', PYTHON_PROBE], cwd, 10)
        found = json.loads(output.strip().splitlines()[-1]) if status == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        found = None
    if not isinstance(found, dict):
        return ['the Python interpreter could not be asked where it imports from']
    named = ['sys.path entry ' + entry for entry in found.get('path', []) if isinstance(entry, str) and names_a_place(entry, places)]
    files = [path for directory in found.get('site', []) if isinstance(directory, str)
             for pattern in ('*.pth', '__editable__*') for path in sorted(Path(directory).glob(pattern))][:MAX_SITE_FILES]
    for path in files:
        try:
            if path.is_file() and path.stat().st_size <= MAX_SITE_FILE_BYTES and text_names_a_place(
                    path.read_text(encoding='utf-8', errors='replace'), places):
                named.append(str(path))
        except OSError:
            continue
    return named


def is_current(proof, step, workspace):
    """An unavailable observation equals another unavailable one whatever changed, so it never keeps a proof current."""
    from .observations import artifact_observations, observations
    from .test_first import implementation_paths
    tests = observations(workspace, step['test_first']['test_paths'])
    implementation = artifact_observations(workspace, implementation_paths(step))
    readable = all(value.get('status') != 'unavailable' for value in [*tests.values(), *implementation.values()])
    return readable and proof.get('test_digests') == tests and proof.get('implementation') == implementation


def current_result(step, entry, workspace):
    proof = entry.get('base_proof')
    if proof and is_current(proof, step, workspace):
        return proof['result']
    return None


def make_proof(contract, state, step, root):
    """The base proof record; a copy that cannot be made or run gives an inconclusive one."""
    from .observations import artifact_observations, observations, readable_observations
    from .test_first import implementation_paths
    workspace = str(state['workspace'])
    tests = observations(workspace, step['test_first']['test_paths'])
    readable_observations(tests)
    record = {'base': state.get('mission_base', {}).get('commit'), 'test_digests': tests,
              'implementation': artifact_observations(workspace, implementation_paths(step))}
    try:
        return dict(record, **run_in_copy(contract, state, step, root, record))
    except Unavailable as error:
        print('prove: ' + str(error))
        return dict(record, result='inconclusive', reason=str(error))


def run_in_copy(contract, state, step, root, record):
    import shutil
    import tempfile
    from .base_copy import remove
    from .git_read import GitError, repository_prefix, run_git, text
    from .lifecycle_verify import counted_test_check
    from .test_first import implementation_paths
    workspace = Path(state['workspace'])
    declared = step['test_first']
    names = implementation_paths(step)
    base = state.get('mission_base', {})
    if base.get('status') not in ('commit', 'empty'):
        raise Unavailable('the mission base is unknown, so there is nothing to compare with')
    unreadable = sorted(name for name, value in record['implementation'].items() if value.get('status') == 'unavailable')
    if unreadable:
        raise Unavailable('the implementation cannot be observed (' + ', '.join(unreadable) + '), so a proof could not '
                          'tell when it changes')
    try:
        top = Path(text(run_git(workspace, 'rev-parse', '--show-toplevel')))
        prefix = repository_prefix(workspace)
    except GitError as error:
        raise Unavailable(str(error)) from error
    repo_names = []
    for name in [*names, *declared['test_paths']]:
        ok, normal = inside(prefix + name)
        if not ok:
            raise Unavailable('a declared path leaves the repository: ' + name)
        repo_names.append(normal)
    implementation_names, test_names = repo_names[:len(names)], repo_names[len(names):]
    places = {str(workspace), str(workspace.resolve()), str(top), str(top.resolve())}
    if any(argument_names_a_place(arg, places) for arg in declared['command']):
        raise Unavailable('the test command names the workspace path, so it would run the workspace, not the copy')
    mission = os.path.relpath(Path(root).resolve(), top.resolve())
    skip = None if mission.startswith('..') else Path(mission).as_posix()
    limit = step.get('verify_timeout', float(os.environ.get('VERIFY_TIMEOUT', '60')))
    counted = counted_test_check(contract, state, step) is not None
    temporary = Path(tempfile.mkdtemp(prefix='mission-prove-'))
    leaks = []
    try:
        copy = temporary / 'control'
        budget = make_copy(top, copy, skip)
        # The copy leaves out ignored files. A declared test that git ignores must pass here before its failure counts.
        bring_tests(top, copy, test_names, budget)
        unchanged(workspace, step, record)
        print('prove: ' + str(budget.files) + ' files copied to a temporary directory; the workspace is not changed')
        control = run_tests(declared['command'], copy / prefix, limit, None)
        print('control, current files: ' + describe(control))
        without = {'exit_status': None, 'error': 'did not run, since the control did not pass'}
        if not control_problem(control, counted):
            # A fresh copy, so bytecode or build output the control left cannot stand in for the old implementation.
            copy = temporary / 'without'
            budget = make_copy(top, copy, skip)
            unchanged(workspace, step, record)
            try:
                put_back(top, copy, base, implementation_names, budget)
                keep_tests_current(top, copy, test_names, budget)
            except (GitError, OSError) as error:
                raise Unavailable('the implementation could not be put back: ' + str(error)) from error
            without = run_tests(declared['command'], copy / prefix, limit, declared.get('failure_matches'))
            print('without the implementation (' + ', '.join(names) + ' as at the mission base): ' + describe(without))
            if judge(control, without, counted)[0] == 'not_red':
                leaks = python_reads_workspace(declared['command'], copy / prefix, places)
    finally:
        try:
            remove(temporary)
        except OSError:
            shutil.rmtree(temporary, ignore_errors=True)
    result, reason = judge(control, without, counted)
    leaks += sorted(key for key, value in os.environ.items() if key not in ('PWD', 'OLDPWD') and names_a_place(value, places))
    if result == 'not_red' and leaks:
        result, reason = 'inconclusive', (reason + '; but the tests may have read the workspace instead of the copy: '
                                          + ', '.join(leaks[:5]))
    return {'result': result, 'reason': reason, 'control': control, 'without_implementation': without,
            'copied_files': budget.files}


def bring_tests(top, copy, names, budget):
    from .base_copy import keep_tests_current
    try:
        keep_tests_current(top, copy, names, budget)
    except OSError as error:
        raise Unavailable('the declared tests could not be copied: ' + str(error)) from error


def unchanged(workspace, step, record):
    from .observations import artifact_observations, observations
    from .test_first import implementation_paths
    if (observations(str(workspace), step['test_first']['test_paths']) != record['test_digests']
            or artifact_observations(str(workspace), implementation_paths(step)) != record['implementation']):
        raise Unavailable('the test or implementation files changed while they were copied')


def describe(run):
    from .validation_tier import describe as counts
    if run.get('error'):
        return run['error']
    text = 'exit ' + str(run['exit_status'])
    detail = counts(run['grade'])
    if run['grade'].get('failed'):
        detail += ', ' + str(run['grade']['failed']) + ' failed'
    return text + (', ' + detail if detail else '')


def prove(contract, state, step, entry, root):
    """Record a base proof for the active step, or for a verified one that is still unconfirmed, and return it."""
    from .approvals import require_approval, validate_approval_workspace
    from .discipline import is_strict
    from .publication import now
    if not is_strict(contract) or 'test_first' not in step:
        raise ValueError('prove requires discipline: strict and a step declaring test_first')
    revalidating = entry.get('revalidating', False)
    verified = entry.get('status') == 'completed'
    if verified:
        require_unconfirmed(state, step, entry)
    elif entry.get('status') != 'in_progress':
        from .lifecycle_start import way_to_start
        raise ValueError(NOT_ACTIVE + way_to_start(contract, state, step, entry))
    require_approval(contract, step, state, revalidating)
    validate_approval_workspace(state)
    proof = make_proof(contract, state, step, root)
    if verified:
        # The label may only speak about the files that the checks passed on.
        require_unconfirmed(state, step, entry)
    proof['timestamp'] = now()
    entry['base_proof'] = proof
    if verified:
        from .test_first import refresh_outcome
        entry['discipline_outcome'] = refresh_outcome(step, entry, state['workspace'])
    return proof


NOT_ACTIVE = 'prove requires the active step, or a verified step whose red/green is unconfirmed. Start it first: '


def require_unconfirmed(state, step, entry):
    """A verified step takes a late proof only while its checks are current and nothing confirms its tests yet."""
    from .coverage import verification_is_current
    from .recovery import step_flag
    label = (entry.get('discipline_outcome') or {}).get('red_green')
    if not verification_is_current(step, state):
        raise ValueError(NOT_ACTIVE + 'start' + step_flag(step['id']) + ' --revalidate, because its files changed after verify')
    if label != 'unconfirmed':
        raise ValueError('step ' + step['id'] + ' is verified and its red/green is ' + str(label) + ', so there is nothing to prove')


def validate_proof(proof):
    if not isinstance(proof, dict) or proof.get('result') not in RESULTS or not isinstance(proof.get('reason'), str):
        raise ValueError('invalid checkpoint discipline record: base_proof')
