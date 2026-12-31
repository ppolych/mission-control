"""Recording manual assessments and running step verification."""
from pathlib import Path


def assess_step(contract, state, step, entry, args):
    from .approvals import has_approval, requires_approval, validate_approval_workspace
    from .publication import now
    if (entry.get('status') != 'in_progress' or args.check is None or not args.rationale
            or not args.rationale.strip() or not args.verdict):
        raise ValueError('assessment needs active step, check index, verdict and rationale')
    if args.check < 0 or args.check >= len(step['verify']) or not isinstance(step['verify'][args.check], dict):
        raise ValueError('not a manual check')
    if requires_approval(contract, step) and not has_approval(contract, step, state, revalidate=entry.get('revalidating', False)):
        raise ValueError('step approval missing or stale; resume and request approval again')
    if contract['schema_version'] == 3 or requires_approval(contract, step):
        validate_approval_workspace(state)
    assessment = {'verdict': args.verdict, 'rationale': args.rationale, 'timestamp': now()}
    if 'validation' in step:
        from .validation_identity import snapshot
        from .publication import digest
        assessment['validation_digest'] = digest(snapshot(step, state))
    entry.setdefault('manual', {})[str(args.check)] = assessment


def verify_step(contract, state, step, entry, args=None, path=None):
    from .approvals import has_approval, requires_approval, validate_approval_workspace
    from .validation_run import run_validation
    from .budgets import no_progress_threshold
    from .coverage import verification_artifacts
    from .discipline import step_outcome
    from .observations import readable_observations
    from .publication import digest, now
    from .settings import MAX_JOURNAL_EVENTS
    schema3 = contract['schema_version'] == 3
    if entry.get('status') != 'in_progress':
        if entry.get('recovery_required'):
            from .lifecycle_start import recovery_needed
            raise ValueError(recovery_needed(step))
        raise ValueError('start step first: start --step ' + step['id'])
    if requires_approval(contract, step) and not has_approval(contract, step, state, revalidate=entry.get('revalidating', False)):
        raise ValueError('step approval missing or stale; resume and request approval again')
    if schema3 or requires_approval(contract, step):
        validate_approval_workspace(state)
    if 'workspace' not in state:
        raise ValueError('legacy checkpoint: resume --workspace PATH first')
    workspace = Path(state['workspace'])
    if not workspace.is_absolute() or not workspace.is_dir():
        raise ValueError('pinned workspace unavailable')
    manual = entry.get('manual', {})
    fast_only = getattr(args, 'fast', False)
    missing = [index for index, check in enumerate(step['verify']) if isinstance(check, dict) and str(index) not in manual]
    if missing and not fast_only:
        raise ValueError('missing manual assessments: ' + str(missing) + '; assess then verify the active attempt')
    if not fast_only and any(value.get('verdict') == 'unverified' for value in manual.values()):
        raise ValueError('manual assessment is unverified; assess the active attempt before verification')
    if schema3 and len(state['journal']) >= MAX_JOURNAL_EVENTS:
        raise ValueError('journal event limit reached; refusing checks before an uncommittable verification')
    outcome = None if fast_only else step_outcome(contract, state, step, entry, args, Path(path).parent.parent if path else None)
    counted = counted_test_check(contract, state, step)
    results, binding = run_validation(step, state, entry, workspace, counted, schema3, fast_only, getattr(args, 'host_metadata', None))
    failed = any(result['code'] for result in results)
    if failed:
        print_similar_paths(results, state)
    if schema3 and not failed:
        validate_approval_workspace(state)
        if requires_approval(contract, step) and not has_approval(contract, step, state, revalidate=entry.get('revalidating', False)):
            raise ValueError('approval inputs changed during verification; inspect and obtain current approval before revalidation')
        receipt = verification_artifacts(step, state['workspace'])
        readable_observations(receipt)
        if binding:
            from .validation_identity import receipt as validation_receipt
            archive_fast(entry)
            if fast_only:
                entry['fast_validation'] = {'receipt': validation_receipt(binding, 'fast', results), 'evidence': results}
                return
            entry['validation_receipt'] = validation_receipt(binding, 'full', results)
    archive_fast(entry)
    entry.setdefault('history', []).append({'evidence': entry.get('evidence', []), 'timestamp': now()})
    entry['evidence'] = results
    entry['status'] = 'pending' if failed else 'completed'
    entry['failed_verification'] = failed
    if schema3:
        if failed:
            entry.pop('verified_artifacts', None)
            entry.pop('validation_receipt', None)
            # This attempt was observed above; only an unfinished one is carried to the next.
            entry.pop('scope_start', None)
        else:
            entry['verified_artifacts'] = receipt
            if entry.get('revalidating') and 'test_first' in step and 'discipline_outcome' in entry:
                from .test_first import refresh_outcome
                outcome = refresh_outcome(step, entry, workspace)
            if outcome:
                if 'test_first' in step:
                    outcome['tests'] = test_count(step, results)
                entry['discipline_outcome'] = outcome
                entry.pop('scope_start', None)
                entry.pop('scope_carried', None)
    if not failed:
        entry.pop('attempt_interrupted', None)
    entry['needs_revalidation'] = bool(failed and schema3 and entry.get('revalidating'))
    if failed and schema3 and step.get('retry', 'inspect') == 'inspect':
        entry['recovery_required'] = True
    key = digest([step['verify'], entry.get('context'), [result['check'] for result in results if result['code']]])
    failures = entry.setdefault('failures', {})
    if not failed:
        failures.clear()
    else:
        failures[key] = failures.get(key, 0) + 1
    record_environment_failure(step, entry, results[-1] if failed else None, no_progress_threshold(contract))
    if failed and failures[key] >= no_progress_threshold(contract):
        state['stop_reason'] = 'no_progress'


def archive_fast(entry):
    """Keep the original fast proof and its host observation when a new run supersedes it."""
    previous = entry.pop('fast_validation', None)
    if previous:
        from .publication import now
        entry.setdefault('history', []).append({'fast_validation': previous, 'timestamp': now()})


ENVIRONMENT_SIGNALS = (1, 2, 9, 15)


def environment_cause(step, result):
    """Why a failed check never reached a result of its own, or None for an ordinary failure.

    A crash signal such as SIGSEGV or SIGABRT is the work's own failure, and so is a program the step itself writes
    that cannot run; only hangups, interrupts, kills and terminations from outside count as the environment."""
    import posixpath
    from .scope_check import covered
    error, status = result.get('error_type'), result.get('command_exit_status')
    check = result.get('identity')
    effects = step.get('effects')
    writes = effects.get('writes', []) if isinstance(effects, dict) else []
    if isinstance(check, list) and check[0] == 'exit0' and len(check) > 1 and '/' in check[1] and covered(posixpath.normpath(check[1]), writes):
        return None
    if error == 'timeout':
        return 'timed out'
    if error == 'signal':
        return 'was killed by signal ' + str(result.get('signal')) if result.get('signal') in ENVIRONMENT_SIGNALS else None
    if status in (126, 127):
        return 'could not run (exit ' + str(status) + ')'
    if error and status is None:
        return 'could not start (' + error + ')'
    return None


def record_environment_failure(step, entry, result, threshold):
    """A timeout or a command that cannot run usually means the environment, not the work; say so."""
    import sys
    cause = environment_cause(step, result) if result else None
    if not cause:
        entry.pop('environment_failure', None)
        return
    entry['environment_failure'] = {'check': result['check'], 'cause': cause}
    hang = ' If the work itself can hang, look there too.' if cause == 'timed out' else ''
    print('check ' + str(result['check']) + ' ' + cause + ': it reached no result of its own, which usually means the '
          'environment, not a failed assertion: a service that is not running, a missing tool or a verify_timeout too '
          'short, which revise can raise.' + hang + ' ' + str(threshold) + ' such failures in a row stop the mission as '
          'no_progress.', file=sys.stderr)


def counted_test_check(contract, state, step):
    """The check whose tests must be counted: the test_first command, for missions started by 0.4.2.13 or later."""
    from .discipline import is_strict
    value = step.get('test_first')
    if 'controller' not in state or not is_strict(contract) or not value or 'uncounted_reason' in value:
        return None
    return ['exit0', *value['command']]


def test_count(step, results):
    """What the final report can say about the tests behind red/green."""
    if 'uncounted_reason' in step['test_first']:
        return {'tier': 'uncounted', 'reason': step['test_first']['uncounted_reason']}
    command = ['exit0', *step['test_first']['command']]
    for result in results:
        if result.get('identity') == command and 'grade' in result:
            return result['grade']
    return {'tier': 'unknown'}


def print_similar_paths(results, state):
    """A declared file that is missing while a similar undeclared one appeared is usually a naming slip."""
    observed = sorted(state.get('scope_observations', {}))
    for result in results:
        check = result['identity']
        if not result['code'] or not isinstance(check, list) or check[0] != 'file':
            continue
        stem = Path(check[1]).name.split('.')[0].lower()
        similar = [name for name in observed if stem and stem in Path(name).name.lower() and name != check[1]]
        if similar:
            print('hint: ' + check[1] + ' is declared but missing, and ' + ', '.join(similar[:3]) + ' appeared without being '
                  'declared; write the declared path, or change the contract with revise (references/mission-guide.md)')
