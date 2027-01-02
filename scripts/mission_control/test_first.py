"""Red/green evidence for a step that declares test_first: recorded facts, not proof of a good test."""
import os

from .settings import MAX_OBSERVED_BYTES

NOT_RUNNABLE_STATUSES = (126, 127)


def implementation_paths(step):
    """Declared writes that are not tests. A directory that holds a test changes with it, so the other writes declared in it stand for it."""
    from .scope_check import covered
    tests = step['test_first']['test_paths']
    names = [name for name in step['effects']['writes'] if name not in tests]
    return [name for name in names if not (any(covered(test, [name]) for test in tests)
                                           and any(other != name and covered(other, [name]) for other in names))]


def validate_test_first(step):
    if 'test_first' not in step:
        return
    import re
    from .validation import check_args
    label = step['id'] + ': test_first '
    value = step['test_first']
    if 'test_first_exempt' in step:
        raise ValueError(label + 'and test_first_exempt cannot both be declared')
    if (not isinstance(value, dict) or not {'command', 'test_paths'} <= set(value)
            or set(value) - {'command', 'test_paths', 'failure_matches', 'uncounted_reason'}):
        raise ValueError(label + 'needs command and test_paths, with optional failure_matches and uncounted_reason')
    if 'uncounted_reason' in value and not (isinstance(value['uncounted_reason'], str) and value['uncounted_reason'].strip()):
        raise ValueError(label + 'uncounted_reason must be a nonblank reason why the runner\'s tests cannot be counted')
    command = value['command']
    try:
        check_args(['exit0', *command] if isinstance(command, list) else None)
    except (ValueError, TypeError) as error:
        raise ValueError(label + 'command must be a nonempty argv array') from error
    if ['exit0', *command] not in step['verify']:
        raise ValueError(label + 'command must also be declared as an exit0 check of the step')
    paths = value['test_paths']
    writes = step['effects']['writes']
    if not isinstance(paths, list) or not paths or set(map(str, paths)) - set(writes):
        raise ValueError(label + 'test_paths must be a nonempty subset of effects.writes; list an existing test too, which does not require changing it')
    if not implementation_paths(step):
        raise ValueError(label + 'needs at least one declared write that is not a test')
    if 'failure_matches' in value:
        try:
            re.compile(value['failure_matches'])
        except (re.error, TypeError) as error:
            raise ValueError(label + 'failure_matches is not a valid pattern') from error


def run_captured(command, workspace, timeout):
    """Return (status, output), the start and end of a long output; it stays in a temporary file and is never stored."""
    import tempfile
    from .processes import supervised_process
    with tempfile.TemporaryFile() as stream:
        process = supervised_process(command, workspace, False, timeout, output=stream)
        stream.seek(0)
        output = stream.read(MAX_OBSERVED_BYTES)
        size = stream.seek(0, 2)
        if size > len(output):
            tail = max(len(output), size - MAX_OBSERVED_BYTES)
            stream.seek(tail)
            # A line break marks skipped bytes; between adjoining parts it would split a message.
            output += (b'\n' if tail > len(output) else b'') + stream.read(MAX_OBSERVED_BYTES)
        return process.returncode, output.decode('utf-8', 'replace')


def refuse(message):
    import sys
    print('red not recorded: ' + message, file=sys.stderr)
    return 1


def instead_of_red(contract, state, step, entry):
    """Once work was verified, only prove can still show that a test fails without it."""
    from .lifecycle_start import way_to_start
    from .recovery import step_flag
    label = (entry.get('discipline_outcome') or {}).get('red_green')
    if entry.get('status') != 'completed':
        way = way_to_start(contract, state, step, entry)
        return 'start it first: ' + way + (', then prove' + step_flag(step['id']) if way.endswith(' --revalidate') else '')
    if label == 'unconfirmed':
        from .coverage import verification_is_current
        if not verification_is_current(step, state):
            return ('the files of this one changed after verify: ' + way_to_start(contract, state, step, entry) + ', then prove' + step_flag(step['id'])
                    + ' shows whether its tests fail without the implementation')
        return 'this one is verified. prove' + step_flag(step['id']) + ' can still show that its tests fail without the implementation'
    return 'this one is verified and its red/green is ' + str(label)


def record_red(contract, state, step, entry):
    """Return 1 when the command is not red; None when a new red record must be committed."""
    import re
    import subprocess
    from .approvals import require_approval, validate_approval_workspace
    from .discipline import is_strict
    from .observations import artifact_observations, observations, readable_observations
    from .publication import now
    from .recovery import step_flag
    if not is_strict(contract) or 'test_first' not in step:
        raise ValueError('red requires discipline: strict and a step declaring test_first')
    if entry.get('status') != 'in_progress':
        raise ValueError('red requires the active step; ' + instead_of_red(contract, state, step, entry))
    if entry.get('revalidating'):
        raise ValueError('red is not for checks-only revalidation; prove' + step_flag(step['id']) + ' shows that a new or changed test '
                         'fails without the implementation')
    require_approval(contract, step, state)
    validate_approval_workspace(state)
    workspace = state['workspace']
    declared = step['test_first']
    baseline = entry.get('first_effect_baseline', {})
    implementation = artifact_observations(workspace, implementation_paths(step))
    started = sorted(name for name, value in implementation.items() if baseline.get(name) != value)
    if started and 'red' not in entry:
        raise ValueError('implementation already changed (' + ', '.join(started) + '), so a failure now would not show the '
                         'earlier state; after the work, run prove, which shows the tests fail without it in a temporary copy, '
                         'or record test-first-note --reason TEXT, instead of undoing work. Next time, put files '
                         'the tests need to compile, such as go.mod, in an earlier step with test_first_exempt')
    if started and implementation != entry['red']['implementation']:
        raise ValueError('implementation changed since the last red; record test-first-note --reason TEXT instead of undoing work')
    digests = observations(workspace, declared['test_paths'])
    readable_observations(digests)
    if all(value['status'] == 'absent' for value in digests.values()):
        return refuse('no declared test file exists yet (' + ', '.join(declared['test_paths']) + '); write the test first')
    limit = step.get('verify_timeout', float(os.environ.get('VERIFY_TIMEOUT', '60')))
    try:
        status, output = run_captured(declared['command'], workspace, limit)
    except subprocess.TimeoutExpired:
        return refuse('command timed out')
    except OSError as error:
        return refuse('command could not run: ' + type(error).__name__)
    if status == 0:
        return refuse('command passed; a failing test must come first. If the work was finished before this step began, also in a '
                      'mission this one revises, run prove' + step_flag(step['id']) + ' and follow the next hint')
    if status < 0 or status in NOT_RUNNABLE_STATUSES:
        return refuse('command could not run to a test result (status ' + str(status) + ')')
    from .validation_tier import grade, ran_nothing
    if ran_nothing(grade(['exit0', *declared['command']], output, require_tests=True)):
        return refuse('the command ran no tests, so nothing failed; check the test names and the file pattern of the runner')
    pattern = declared.get('failure_matches')
    if pattern is not None and not re.search(pattern, output):
        return refuse('failure output did not match failure_matches; this looks like a different failure. Fix the test, record test-first-note '
                      '--reason TEXT, or use revise for a new pattern. Do not delete the mission directory to start over.')
    if 'red' in entry:
        entry.setdefault('red_history', []).append(entry['red'])
    entry['red'] = {'exit_status': status, 'failure_match': 'matched' if pattern is not None else 'exit_only',
                    'test_digests': digests, 'implementation': implementation, 'timestamp': now()}
    return None


def record_note(contract, step, entry, args):
    from .discipline import is_strict, nonblank
    from .publication import now
    if not is_strict(contract) or 'test_first' not in step:
        raise ValueError('test-first-note requires discipline: strict and a step declaring test_first')
    if entry.get('status') != 'in_progress':
        raise ValueError('test-first-note requires the active step')
    reason = args.reason if nonblank(args.reason) else args.rationale
    if not nonblank(reason):
        raise ValueError('test-first-note requires a nonblank --reason (--rationale is accepted too)')
    entry.setdefault('test_first_notes', []).append({'reason': reason, 'timestamp': now()})


def red_problem(step, entry, workspace):
    """None when the recorded red confirms the current files, else why it does not."""
    from .observations import artifact_observations, observations
    red = entry.get('red')
    if not red:
        return 'no red was recorded'
    if observations(workspace, step['test_first']['test_paths']) != red['test_digests']:
        return 'test files changed after red'
    if artifact_observations(workspace, implementation_paths(step)) == red['implementation']:
        return 'implementation did not change since red'
    return None


def red_green_status(step, entry, workspace, revalidating=False):
    """Confirmed needs red, the same test files and a changed implementation; a current prove that failed without
    the implementation confirms too; a note makes it unconfirmed. A current prove result is always reported."""
    from .base_proof import current_result
    proof = current_result(step, entry, workspace)
    extra = {'base_proof': proof} if proof else {}
    problem = red_problem(step, entry, workspace)
    if problem is None:
        return dict(extra, red_green='confirmed', failure_match=entry['red']['failure_match'])
    if proof == 'red_against_base':
        return dict(extra, red_green='confirmed_against_base')
    notes = entry.get('test_first_notes')
    if notes:
        return dict(extra, red_green='unconfirmed', test_first_notes=notes)
    if revalidating:
        reason = problem if not proof else 'prove found ' + proof + ': ' + entry['base_proof']['reason']
        return dict(extra, red_green='unconfirmed', revalidation_reason=reason)
    if proof:
        raise ValueError('prove found ' + proof + ': ' + entry['base_proof']['reason'] + '. Improve the tests and run '
                         'prove again, or record test-first-note --reason TEXT, which marks the result unconfirmed.')
    raise ValueError(problem + '; run red before implementing, run prove to show the tests fail without the '
                     'implementation, or record test-first-note --reason TEXT, which marks the result unconfirmed. '
                     'Do not undo work to satisfy this.')


def refresh_outcome(step, entry, workspace):
    """Keep the original work outcome, but derive test claims from the files checked this time."""
    outcome = entry['discipline_outcome'].copy()
    if outcome.get('red_green') == 'not_applicable_no_change':
        return outcome
    for key in ('red_green', 'failure_match', 'base_proof', 'test_first_notes', 'revalidation_reason'):
        outcome.pop(key, None)
    outcome.update(red_green_status(step, entry, workspace, revalidating=True))
    return outcome


def test_first_advice(contract, step, entry, workspace):
    """The next test-first command for the active step: 'red', 'prove', 'note', 'satisfied', or None when the work comes next.

    red is advised only while the implementation is as the step found it, since red refuses otherwise; prove only
    after the implementation began without a red that confirms it, and only when its files can be observed, since
    prove refuses unreadable tests and an unobservable implementation never yields a current proof; note when a
    current prove did not confirm the tests and nothing explains why; satisfied when a proof shows that the work was
    there before the step began."""
    from .base_proof import current_result
    from .discipline import is_strict
    from .observations import artifact_observations, observations
    revalidating = entry.get('revalidating', False)
    if not workspace or not is_strict(contract) or 'test_first' not in step:
        return None
    if revalidating and 'discipline_outcome' in entry:
        # Only a test that changed after its red or its proof can still be shown to fail without the implementation.
        seen = [*observations(workspace, step['test_first']['test_paths']).values(),
                *artifact_observations(workspace, implementation_paths(step)).values()]
        changed = (entry['discipline_outcome'].get('red_green') in ('confirmed', 'confirmed_against_base')
                   and not any(value.get('status') == 'unavailable' for value in seen)
                   and red_problem(step, entry, workspace) in ('no red was recorded', 'test files changed after red'))
        return 'prove' if changed and current_result(step, entry, workspace) is None else None
    implementation = artifact_observations(workspace, implementation_paths(step))
    baseline = entry.get('first_effect_baseline', {})
    started = any(baseline.get(name) != value for name, value in implementation.items())
    notes = entry.get('test_first_notes')
    red = entry.get('red')
    if not red and not started:
        if notes or revalidating:
            return None
        proof = current_result(step, entry, workspace)
        if proof != 'red_against_base':
            # red refuses tests that pass and names prove, so red cannot be the answer to a proof of such tests.
            fails = (entry.get('base_proof', {}).get('control') or {}).get('exit_status')
            return 'note' if proof and not fails else 'red'
        # A test written in this step is a change, so the ordinary verify records it.
        written = artifact_observations(workspace, step['effects']['writes'])
        return 'satisfied' if all(baseline.get(name) == value for name, value in written.items()) else None
    if red:
        problem = red_problem(step, entry, workspace)
        if problem is None or implementation == red['implementation']:
            # Confirmed, or nothing implemented since red: implement, or run red again after a test change.
            return 'red' if problem == 'test files changed after red' and not revalidating else None
    tests = observations(workspace, step['test_first']['test_paths'])
    if any(value.get('status') == 'unavailable' for value in [*tests.values(), *implementation.values()]):
        return None
    result = current_result(step, entry, workspace)
    if result is None:
        return 'prove'
    return 'note' if result != 'red_against_base' and not notes else None


def late_proof(contract, state):
    """The first verified step that prove can still confirm, or None.

    Only a test that changed after its red, or that never had one, is worth a proof. A recorded reason settles the
    question, and a proof of the current files is not asked for twice, whatever it found."""
    from .base_proof import current_result
    from .coverage import verification_is_current
    from .observations import artifact_observations, observations
    workspace = state.get('workspace')
    for step in contract['steps']:
        entry = state['steps'].get(step['id'], {})
        outcome = entry.get('discipline_outcome') or {}
        if (not workspace or 'test_first' not in step or entry.get('status') != 'completed' or outcome.get('red_green') != 'unconfirmed'
                or entry.get('test_first_notes') or not verification_is_current(step, state)):
            continue
        seen = [*observations(workspace, step['test_first']['test_paths']).values(),
                *artifact_observations(workspace, implementation_paths(step)).values()]
        if (not any(value.get('status') == 'unavailable' for value in seen) and current_result(step, entry, workspace) is None
                and red_problem(step, entry, workspace) in ('no red was recorded', 'test files changed after red')):
            return step['id']
    return None
