"""Name the next lifecycle command from recorded state; the hint never grants authority."""

DEFAULT_MISSION = '.mission'


def _report(action, argv, note, root, step=None, requires_user=False):
    command = list(argv)
    if command and root is not None and str(root) != DEFAULT_MISSION:
        command += ['--mission', str(root)]
    return {'action': action, 'step': step, 'argv': command, 'note': note, 'requires_user': requires_user,
            'advisory': True, 'retry_authorized': False}


def _active_step(contract, state, root, guidance_rows):
    from .guidance import step_guidance
    for step in contract['steps']:
        if state['steps'].get(step['id'], {}).get('status') != 'in_progress':
            continue
        identifier = step['id']
        guidance = guidance_rows[identifier] if guidance_rows is not None else step_guidance(contract, state, step, True)
        if guidance['suggested_action'] == 'inspect_approval':
            return _report('inspect_approval', [], 'Approval is missing or stale. Inspect the work and request a current decision '
                           'before continuing. Respect recovery and resume rules.', root, identifier, requires_user=True)
        if guidance['suggested_action'] == 'inspect_validation':
            return _report('inspect_validation', [], 'Inspect the workspace, tools and controller before reassessing or verifying.',
                           root, identifier)
        from .test_first import test_first_advice
        advice = test_first_advice(contract, step, state['steps'][identifier], state.get('workspace'))
        if advice == 'red':
            note = ('The test changed after red and nothing is implemented yet: run red again.' if 'red' in state['steps'][identifier]
                    else 'Write the test, then show it fails before implementing.')
            return _report('red', ['red', '--step', identifier], note, root, identifier)
        if advice == 'prove':
            return _report('prove', ['prove', '--step', identifier],
                           'After the work, show the tests fail without the implementation. It runs them in a temporary '
                           'copy and does not change the workspace.', root, identifier)
        if advice == 'note':
            reason = state['steps'][identifier]['base_proof']['reason']
            return _report('test_first_note', ['test-first-note', '--step', identifier, '--reason', 'TEXT'],
                           'prove did not confirm the tests: ' + reason + '. Improve the tests and prove again, '
                           'or record why.', root, identifier)
        pending = guidance['missing_assessments'] + guidance['unverified_assessments']
        if pending:
            argv = ['assess', '--step', identifier, '--check', str(pending[0]), '--verdict', 'VERDICT', '--rationale', 'TEXT']
            return _report('assess', argv, 'Inspect the actual result, then record an evidence-based verdict.', root, identifier)
        return _report('verify', ['verify', '--step', identifier], 'Finish the work first; verify runs the declared checks.', root, identifier)
    return None


def _open_step(contract, state, root):
    from .guidance import step_guidance
    for step in contract['steps']:
        identifier = step['id']
        action = step_guidance(contract, state, step, False)['suggested_action']
        if action == 'inspect_recovery':
            return _report('inspect_recovery', ['recovery', '--step', identifier],
                           'Inspect files and external outcomes before any retry.', root, identifier)
        if action == 'wait_for_approval':
            digest = state['steps'][identifier]['approval_request']['digest']
            argv = ['approve', '--step', identifier, '--digest', digest, '--rationale', 'TEXT']
            return _report('wait_for_user_decision', argv,
                           "Show the complete current request and wait. If missing, repeat start with the same mode. "
                           "Run approve or deny only with the user's explicit reply.",
                           root, identifier, requires_user=True)
        if action == 'inspect_then_revalidate':
            return _report('revalidate', ['start', '--step', identifier, '--revalidate'],
                           'Run checks only; do not repeat the work.', root, identifier)
        if action == 'inspect_then_start':
            return _report('start', ['start', '--step', identifier],
                           'Inspect the current workspace first. Exit 3 means a user decision is required.', root, identifier)
    return None


def _current_verdicts(contract, state):
    """What finish will see: a review made stale by a revalidation or a changed evidence file no longer counts."""
    from .coverage import coverage_report
    try:
        return {row['id']: row['status'] for row in coverage_report(contract, state)['criteria']}
    except (ValueError, OSError):
        return {key: value.get('verdict') for key, value in state.get('acceptance_reviews', {}).items()}


def _review_step(contract, state, root):
    if contract['schema_version'] != 3:
        return None
    verdicts = _current_verdicts(contract, state)
    for item in contract.get('acceptance', []):
        if verdicts.get(item['id']) != 'supported':
            argv = ['criterion-review', '--criterion', item['id'], '--verdict', 'VERDICT', '--rationale', 'TEXT',
                    '--evidence-ref', 'check:STEP:INDEX']
            for kind in item.get('evidence_kinds', []):
                argv += ['--evidence-kind', kind]
            return _report('criterion_review', argv, 'Inspect `coverage`, then record what the evidence shows.', root)
    return None


def _stale_after_finish(contract, state, root):
    if contract['schema_version'] != 3:
        return None
    from .coverage import coverage_report, stale_steps
    stale = stale_steps(contract, state)
    if stale:
        return _report('revalidate', ['start', '--step', stale[0], '--revalidate'],
                       'Inspect coverage for changes, including controller identity, before rerunning this step alone; this reopens the mission for a new '
                       'finish and goal review.', root, stale[0])
    # A criterion can cite a file outside the mapped steps' outputs and watches.
    # Its review can become stale while every verification receipt stays current.
    unsupported = [row['id'] for row in coverage_report(contract, state)['criteria'] if row['status'] != 'supported']
    if unsupported:
        return _report('resume', ['resume'],
                       'Acceptance evidence needs a new review for: ' + ', '.join(unsupported)
                       + '. Inspect the evidence, then resume for checks-only revalidation and a new goal review.', root)
    return None


def _panel_step(contract, state, root):
    from .panel import evaluate
    result = evaluate(contract, state)
    if not result or result['satisfied']:
        return None
    needs = '; '.join(result['missing'])
    if result.get('findings') and result['open_findings'] and result['current_votes'] >= result['required_votes']:
        finding = result['open_findings'][0]
        argv = ['finding-record', '--finding', finding['id'], '--digest', result['evidence_digest'],
                '--disposition', 'DISPOSITION', '--evidence-ref', 'check:STEP:INDEX', '--rationale', 'TEXT']
        return _report('acceptance_panel', argv, 'Inspect the finding and cite current evidence for the disposition. ' + needs, root)
    if result['current_votes'] < result['required_votes']:
        role, note = 'skeptic', ''
    elif any('review' in text or 'finding' in text for text in result['missing']):
        role, note = 'reviewer', ''
    else:
        role, note = 'skeptic', 'Fix what the refuting votes name first; any change makes the old votes stale. '
    command = 'skeptic-record' if role == 'skeptic' else 'review-record'
    return _report('acceptance_panel', ['brief', '--role', role],
                   note + 'Give the brief to an explore subagent, save its whole reply verbatim under .mission/replies/, then ' + command
                   + ' --content THAT_FILE. Panel needs: ' + needs + '.', root)


def next_action(contract, state, root=None, guidance_rows=None):
    from .reports import goal_review_status
    stop = state.get('stop_reason')
    if stop == 'done_verified':
        stale = _stale_after_finish(contract, state, root)
        if stale:
            return stale
        if goal_review_status(state) == 'missing' or contract.get('acceptance_panel', {}).get('mode') == 'enforce':
            panel = _panel_step(contract, state, root)
            if panel:
                return panel
        if goal_review_status(state) == 'missing':
            return _report('goal_review', ['goal-review', '--verdict', 'VERDICT', '--rationale', 'TEXT'],
                           'Compare the combined outcome with the original goal.', root)
        open_paths = sorted(name for name, record in state.get('scope_observations', {}).items() if record.get('status') == 'open')
        if open_paths:
            argv = ['scope-note', '--path', open_paths[0], '--disposition', 'mine|not_mine|unknown', '--rationale', 'TEXT']
            return _report('scope_note', argv, 'Inspect the observed change, then record a statement; it is not proof.', root)
        note = 'Report the final label, evidence and unresolved work.'
        unconfirmed = [name for name, entry in state['steps'].items()
                       if (entry.get('discipline_outcome') or {}).get('red_green') == 'unconfirmed']
        if unconfirmed:
            note += ' Name each step whose test did not fail first, and why: unconfirmed red/green: ' + ', '.join(unconfirmed) + '.'
        not_red = [name for name, entry in state['steps'].items()
                   if (entry.get('discipline_outcome') or {}).get('base_proof') == 'not_red']
        if not_red:
            note += ' Say that the tests also passed without the implementation for: ' + ', '.join(not_red) + '.'
        if goal_review_status(state) == 'pass' and contract.get('discipline') == 'strict':
            note += ' Before any push, commit the result and run gate --commit SHA; it is read-only and proves content, not authorship.'
        return _report('report_outcome', [], note, root)
    if stop:
        note = 'Stopped as ' + stop + '. Report it; resume only when the user asks.'
        from .budgets import no_progress_threshold
        # Only the step whose repeated failure reached the threshold stopped the mission; others may be stale.
        causes = [name + ' check ' + str(entry['environment_failure']['check']) + ' ' + entry['environment_failure']['cause']
                  for name, entry in state['steps'].items() if entry.get('environment_failure')
                  and max(entry.get('failures', {}).values(), default=0) >= no_progress_threshold(contract)]
        if stop == 'no_progress' and causes:
            note += (' The repeated failure is the environment, not the code: ' + '; '.join(causes) + '. Say what the check '
                     'needs, such as a running service or a longer verify_timeout through revise.')
        return _report('inspect_stop_reason', [], note, root, requires_user=True)
    found = _active_step(contract, state, root, guidance_rows) or _open_step(contract, state, root)
    if found:
        return found
    if all(state['steps'].get(step['id'], {}).get('status') == 'completed' for step in contract['steps']):
        if contract['schema_version'] == 3:
            from .coverage import stale_steps
            stale = stale_steps(contract, state)
            if stale:
                return _report('revalidate', ['start', '--step', stale[0], '--revalidate'],
                               'Inspect coverage for the stale evidence, rerun the checks, then review the criteria again.', root, stale[0])
        return _review_step(contract, state, root) or _report('finish', ['finish'], 'Finish checks current coverage.', root)
    return _report('ask_user', [], 'No step can run: inspect denials, budgets and dependencies, then report them.',
                   root, requires_user=True)


def print_hint(contract, state, root):
    """Stdout stays stable for parsers; the hint goes to stderr."""
    import shlex
    import sys
    report = next_action(contract, state, root)
    target = shlex.join(report['argv']) if report['argv'] else 'no command (' + report['action'] + ')'
    print('next (advisory): ' + target + ' -- ' + report['note'], file=sys.stderr)
