"""Name the next lifecycle command from recorded state; the hint never grants authority."""

DEFAULT_MISSION = '.mission'
MAX_NAMED_REVIEWS = 8
READ_ONLY = ('recovery', 'brief', 'coverage', 'gate', 'handoff')


def mission_option(root):
    """argparse reads a directory such as -m as a flag unless it is joined to the option."""
    return ['--mission=' + str(root)] if str(root).startswith('-') else ['--mission', str(root)]


def _report(action, argv, note, root, step=None, requires_user=False):
    command = []
    for word in argv:
        # argparse reads a value such as -one as a flag unless it is joined to its option.
        if command and command[-1] in ('--step', '--criterion', '--path') and word.startswith('-'):
            command[-1] += '=' + word
        else:
            command.append(word)
    if root is not None and str(root) != DEFAULT_MISSION:
        command += mission_option(root) if command else []
        if any(sign in note for sign in ('`', ' --', 'gate ')):
            import shlex
            note += ' Add ' + shlex.join(mission_option(root)) + ' to every command.'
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
            return _report('inspect_approval', ['block', '--step', identifier, '--reason', 'TEXT'],
                           'The approval no longer covers this step, because something it covered changed. After block, follow '
                           'the next hint, which leads back to an approval request.', root, identifier, requires_user=True)
        if guidance['suggested_action'] == 'inspect_validation':
            return _report('inspect_validation', [], 'Inspect the workspace, tools and controller before reassessing or verifying.', root, identifier)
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
            return _report('assess', argv, 'Finish the work first. Then inspect the actual result and record an evidence-based verdict.', root, identifier)
        if advice == 'satisfied':
            return _report('already_satisfied', ['verify', '--step', identifier, '--already-satisfied', '--rationale', 'TEXT'],
                           'The work was there before this step began, and prove shows that the tests need it. If more work remains, do it '
                           'first.', root, identifier)
        return _report('verify', ['verify', '--step', identifier], 'Checks only: do not repeat the work.' if state['steps'][identifier].get('revalidating')
                       else 'Finish the work first; verify runs the declared checks.', root, identifier)
    return None


def _open_step(contract, state, root):
    from .guidance import step_guidance
    waiting = None
    for step in contract['steps']:
        identifier = step['id']
        action = step_guidance(contract, state, step, False)['suggested_action']
        history = state['steps'].get(identifier, {}).get('recovery_history')
        if action == 'inspect_recovery' and history and history[-1]['resolution'] in ('partial', 'unknown'):
            # Independent steps may continue; this one waits for the user.
            waiting = waiting or _report('inspect_recovery', ['recovery', '--step', identifier], 'Recorded as ' + history[-1]['resolution']
                           + ', so the step stays blocked. Report what is unclear to the user; run recover again once it is known.',
                           root, identifier, requires_user=True)
            continue
        from .recovery import joined_retry
        retry = joined_retry(contract, state, step, state['steps'].get(identifier, {}))
        if action == 'inspect_recovery':
            return _report('inspect_recovery', ['recovery', '--step', identifier],
                           retry or 'Inspect files and external outcomes before any retry.', root, identifier)
        if action == 'wait_for_approval':
            from .approvals import request_is_current
            request = state['steps'][identifier]['approval_request']
            if not request_is_current(contract, step, state):
                return _report('start', ['start', '--step', identifier] + ['--revalidate'] * request['revalidate'], 'A watched input changed after '
                               'the approval request, so an answer to it no longer counts. This prints a new request for the user.', root, identifier)
            argv = ['approve', '--step', identifier, '--digest', request['digest'], '--rationale', 'TEXT']
            return _report('wait_for_user_decision', argv,
                           "Show the complete current request and wait. If missing, repeat start with the same mode. "
                           "Run approve or deny only with the user's explicit reply.",
                           root, identifier, requires_user=True)
        if action == 'inspect_then_revalidate':
            return _report('revalidate', ['start', '--step', identifier, '--revalidate'],
                           retry or 'Run checks only; do not repeat the work.', root, identifier)
        if action == 'inspect_then_start':
            return _report('start', ['start', '--step', identifier],
                           retry or 'Inspect the current workspace first. Exit 3 means a user decision is required.'
                           + (' If the interrupted work is complete, add --revalidate to run only the checks.'
                              if state['steps'].get(identifier, {}).get('needs_revalidation') else ''), root, identifier)
    return waiting


REVIEW_NOTE = 'Inspect the evidence, then record what it shows; `coverage --compact` lists what is open.'
JOIN_NOTE = ' After inspecting, one shell call can join the reviews and '
VOTE_NOTE = 'Record every remaining reply before changing the work; print a brief only for a vote nobody was asked for. '


def _finish_argvs(contract, state, root):
    """finish, and the briefs that the panel still needs after it; work it already judged needs none."""
    try:
        panel = panel_step(contract, state, root) or {'argv': []}
    except (ValueError, OSError):
        panel = {'argv': []}
    roles = [panel['argv'][2]] if panel['argv'][:1] == ['brief'] else []
    if roles == ['skeptic'] and 'a readable bug review' in panel['note']:
        roles.append('reviewer')
    return [_report('finish', argv, '', root)['argv'] for argv in (['finish'], *(['brief', '--role', role, '--save'] for role in roles))]


def _finish_advice(contract, state, root):
    import shlex
    argvs = _finish_argvs(contract, state, root)
    return _report('finish', ['finish'], 'Finish checks current coverage.' + (
        ' One call can join it with the briefs: `' + ' && '.join(map(shlex.join, argvs)) + '`.' if len(argvs) > 1 else ''), root)


def _review_advice(contract, items, root, following):
    """Name the first criterion to review, the others that are ready, and what can follow in the same shell call."""
    import shlex
    first = items[0]
    mapped = [step['id'] for step in contract['steps'] if first['id'] in step.get('acceptance_refs', [])]
    argv = ['criterion-review', '--criterion', first['id'], '--verdict', 'VERDICT', '--rationale', 'TEXT',
            '--evidence-ref', 'check:' + (mapped[0] if len(mapped) == 1 else 'STEP') + ':INDEX']
    if 'source' in first.get('evidence_kinds', []):
        argv += ['--evidence-ref', 'source:URL']
    for kind in first.get('evidence_kinds', []):
        argv += ['--evidence-kind', kind]
    others = [item['id'] for item in items[1:]]
    note = REVIEW_NOTE
    if others:
        note += ' Also ready for review: ' + ', '.join(others[:MAX_NAMED_REVIEWS])
        note += ' and ' + str(len(others) - MAX_NAMED_REVIEWS) + ' more.' if len(others) > MAX_NAMED_REVIEWS else '.'
    note += JOIN_NOTE + '`' + ' && '.join(map(shlex.join, following)) + '` with &&.'
    return _report('criterion_review', argv, note, root)


def _ready_reviews(contract, state):
    """Criteria nobody has reviewed yet although every step they map to is completed with a current receipt."""
    from .contract_index import requirement_steps
    if contract.get('schema_version') != 3:
        return []
    index = requirement_steps(contract)
    reviewed = state.get('acceptance_reviews', {})
    ready = [item for item in contract['acceptance'] if item['id'] not in reviewed and index[item['id']]
             and all(state['steps'].get(step['id'], {}).get('status') == 'completed' for step in index[item['id']])]
    if not ready:
        return []
    # A later step may have changed a file an earlier one declared; the controller would refuse that review.
    from .coverage import stale_steps
    try:
        stale = set(stale_steps(contract, state))
    except (ValueError, OSError):
        return []
    return [item for item in ready if stale.isdisjoint(step['id'] for step in index[item['id']])]


def _completion_action(contract, state, root, coverage):
    """Use a single read-only coverage projection for the next command and its explanation."""
    if contract['schema_version'] != 3:
        return None
    if coverage is None:
        from .coverage import coverage_report
        try:
            coverage = coverage_report(contract, state, include_stale=True)
        except (ValueError, OSError):
            return _report('inspect_validation', [], 'Inspect unavailable acceptance evidence before continuing.', root)
    stale = coverage['stale_steps']
    if stale:
        finished = state.get('stop_reason') == 'done_verified'
        note = ('Inspect `coverage --compact` for changes, including controller identity, before rerunning this step alone; '
                'this reopens the mission for a new finish and goal review.' if finished else
                'Inspect `coverage --compact` for the stale evidence, rerun the checks, then review the criteria again.')
        return _report('revalidate', ['start', '--step', stale[0], '--revalidate'], note, root, stale[0])
    unsupported = [row for row in coverage['criteria'] if row['status'] != 'supported']
    if unsupported:
        if state.get('stop_reason') == 'done_verified':
            return _report('resume', ['resume'], 'Acceptance evidence needs a new review for: '
                           + ', '.join(row['id'] for row in unsupported)
                           + '. Inspect the evidence, then resume for checks-only revalidation and a new goal review.', root)
        waiting = [row for row in unsupported if not row['review'] or row['stale']]
        unmet = [row['id'] for row in unsupported if row not in waiting and row['status'] == 'unmet']
        if not waiting and unmet:
            return _report('fix_unmet', [], 'Recorded as unmet: ' + ', '.join(unmet) + '. Change the declared files, run start --step ID '
                           '--revalidate for the step that owns them, verify and review again. If another file must change, propose a '
                           'revision that declares it, or report the gap to the user.', root)
        if not waiting:
            return _report('obtain_evidence', [], 'Recorded as unverified: ' + ', '.join(row['id'] for row in unsupported) + '. Obtain the '
                           'missing evidence and review again with criterion-review, or report to the user what could not be checked.', root)
        if len(waiting) < len(unsupported):
            return _review_advice(contract, waiting, root, [['coverage', '--compact']])
        return _review_advice(contract, waiting, root, _finish_argvs(contract, state, root))
    return None


def decided(finding):
    """Somebody confirmed the finding for this version of the work, so only a change can settle it."""
    return finding.get('disposition') == 'confirmed' and 'rationale' in finding.get('history', [{}])[-1]


def panel_step(contract, state, root):
    from .panel import evaluate
    result = evaluate(contract, state)
    if not result or result['satisfied']:
        return None
    needs = '; '.join(result['missing'])
    from .panel_rounds import MAX_REFUSED_VERSIONS
    # What an earlier version got wrong and this one passed needs only its disposition, not a stop.
    stale = all(item.get('disposition') == 'stale' for item in result['open_findings'])
    undecided = any(not decided(item) for item in result['open_findings'])
    if not result['refuted'] and result.get('findings') and undecided and result['current_votes'] >= result['required_votes'] and (
            result['refused_versions'] < MAX_REFUSED_VERSIONS or stale and not result['incorrect']):
        finding = next(item for item in result['open_findings'] if not decided(item))
        argv = ['finding-record', '--finding', finding['id'], '--digest', result['evidence_digest'],
                '--disposition', 'DISPOSITION', '--evidence-ref', 'check:STEP:INDEX', '--rationale', 'TEXT']
        return _report('acceptance_panel', argv, 'Inspect the finding and cite current evidence for the disposition. ' + needs, root)
    # A finding of an earlier version says nothing about a new one that the voters have not seen.
    unseen = stale and result['current_votes'] < result['required_votes']
    blocked = result['refuted'] or result['incorrect'] or result['open_findings'] and not unseen
    if blocked and result['refused_versions'] >= MAX_REFUSED_VERSIONS:
        return _report('acceptance_panel', [], 'The panel refused ' + str(result['refused_versions']) + ' versions of this work. Stop '
                       'changing it and report the open gaps to the user, who can change the contract or name a new approach. '
                       + ('To accept the work as it is, the user agrees to a revision with acceptance_panel mode none. '
                          if result['mode'] == 'enforce'
                          else 'In observe mode goal-review still accepts a pass that names the gaps. ') + needs + '.', root, requires_user=True)
    if blocked and not any(step['effects']['writes'] for step in contract['steps']):
        return _report('acceptance_panel', [], 'The contract declares no writes, so no change can make a new version for the panel. '
                       'Report the gaps to the user; to change files, propose a revision that declares them. ' + needs + '.',
                       root, requires_user=True)
    if result['refuted']:
        first = ('If a reviewer was asked too, record that reply first with review-record: it is refused after a change. '
                 if any('bug review' in item for item in result['missing']) else '')
        return _report('acceptance_panel', [], first + 'Fix what the refuting votes name now: change the files, run start --step ID '
                       '--revalidate for the step that owns them, verify, review its criteria and finish, then print new briefs. '
                       'More votes on the same work do not count. Do not break correct work for a vote that contradicts the '
                       'request; report that vote instead. Panel needs: ' + needs + '.', root)
    if result.get('findings') and result['open_findings'] and not undecided and result['current_votes'] >= result['required_votes']:
        return _report('acceptance_panel', [], 'Fix the confirmed findings: change the files, run start --step ID --revalidate for '
                       'the step that owns them, verify, review its criteria and finish, then print new briefs. ' + needs + '.', root)
    votes = result['votes']
    if votes['not_refuted'] * 2 <= result['current_votes'] or result['current_votes'] < result['required_votes']:
        role, note = 'skeptic', 'Replace each unreadable reply with a new vote. ' if votes['inconclusive'] else ''
    else:
        role = 'reviewer'
        note = 'Fix what the review names first, unless it is mistaken. ' if result['open_findings'] or result['incorrect'] else ''
    command = 'skeptic-record' if role == 'skeptic' else 'review-record'
    asked = result['required_votes'] - result['current_votes'] if role == 'skeptic' else 1
    receivers = 'an explore subagent, save its' if asked < 2 else str(asked) + ' explore subagents at the same time, save each'
    if role == 'skeptic' and 0 < result['current_votes'] < result['required_votes'] and not note:
        return _report('acceptance_panel', ['skeptic-record', '--content', 'REPLY_FILE'],
                       VOTE_NOTE + 'Panel needs: ' + needs + '.', root)
    return _report('acceptance_panel', ['brief', '--role', role, '--save'],
                   note + 'Give the printed prompt to ' + receivers + ' whole reply verbatim under '
                   + str(root or DEFAULT_MISSION) + '/replies/, then ' + command
                   + ' --content THAT_FILE. Record every reply before changing the work, also one that '
                   'refutes: a version the panel accepts needs no change for minor findings. Panel needs: ' + needs + '.', root)


def next_action(contract, state, root=None, guidance_rows=None, coverage=None):
    import shlex
    from .reports import goal_review_status
    if root is not None:
        from .revisions import successor
        later = successor(root)
        if later:
            return _report('continue_revision', ['handoff', '--compact', *mission_option(later)], 'This mission was revised. Continue only the '
                           'revision, and use its directory in every command.', None)
    stop = state.get('stop_reason')
    if stop == 'done_verified':
        stale = _completion_action(contract, state, root, coverage)
        if stale:
            return stale
        if goal_review_status(state) == 'missing' or contract.get('acceptance_panel', {}).get('mode') == 'enforce':
            panel = panel_step(contract, state, root)
            if panel:
                return panel
        if goal_review_status(state) == 'missing':
            return _report('goal_review', ['goal-review', '--verdict', 'VERDICT', '--rationale', 'TEXT'],
                           'Compare the combined outcome with ' + ('each sentence of request.text in the contract.' if 'request' in contract
                                                                   else 'the original goal.')
                           + (' The panel accepted this version: report minor findings in your answer, where they need '
                              'no record, instead of fixing them, because any change needs a new panel.'
                              if contract.get('acceptance_panel', {}).get('mode') == 'enforce' else '')
                           + ' Join the export to it with &&: ' + shlex.join(_report('metrics', ['metrics'], '', root)['argv'])
                           + ' >> ' + shlex.quote(str(root or DEFAULT_MISSION) + '/metrics.jsonl') + '.', root)
        from .scope_check import current_status, unanswered
        records = state.get('scope_observations', {})
        unknown = sorted(name for name, record in records.items() if current_status(record, name, state.get('workspace')) == 'open')
        open_paths = [name for name in unknown if unanswered(records[name], name, state['workspace'])]
        if open_paths:
            argv = ['scope-note', '--path', open_paths[0], '--disposition', 'mine|not_mine|unknown', '--rationale', 'TEXT']
            return _report('scope_note', argv, 'Inspect the observed change, then record a statement; it is not proof.'
                           + (' ' + str(len(open_paths)) + ' paths are open; a directory as --path, or . for all, covers them.'
                              if len(open_paths) > 1 else ''),
                           root)
        note = 'Report the final label, evidence and unresolved work.'
        if unknown:
            note += ' Undeclared changes of unknown origin, which gate refuses: ' + ', '.join(unknown[:MAX_NAMED_REVIEWS]) + '.'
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
            note += (' The check could not finish, which is usually the environment: ' + '; '.join(causes) + '. If the work itself '
                     'can hang, look there first. Otherwise say what the check needs, such as a running service or a longer verify_timeout through revise.')
        if stop in ('budget_exhausted', 'max_iterations'):
            note += ' Resuming adds no attempts; a larger budget needs revise.'
        denied = [name for name, entry in state['steps'].items() if entry.get('approval_denied')]
        if denied:
            from .approvals import denied_text
            note += ' ' + denied_text(denied)
        return _report('inspect_stop_reason', [], note, root, requires_user=True)
    if 'workspace' not in state:
        return _report('resume', ['resume', '--workspace', 'PATH'], 'This checkpoint pins no workspace. Name the directory the mission works in.', root)
    found = _active_step(contract, state, root, guidance_rows) or _open_step(contract, state, root)
    complete = not found and all(state['steps'].get(step['id'], {}).get('status') == 'completed' for step in contract['steps'])
    if complete or found and found['action'] == 'start':
        from .test_first import late_proof
        late = late_proof(contract, state)
        if late:
            return _report('prove', ['prove', '--step', late], 'The test changed after its red, or had none. This shows in a temporary copy '
                           'that it fails without the work. Run it before the criterion reviews, because they also cover its record.',
                           root, late)
    if found and found['action'] == 'start':
        # Review a finished step while its evidence is at hand, before the next one begins.
        reviews = _ready_reviews(contract, state)
        if reviews:
            return _review_advice(contract, reviews, root, [found['argv']])
    if found:
        return found
    if complete:
        return _completion_action(contract, state, root, coverage) or _finish_advice(contract, state, root)
    return _report('ask_user', [], 'No step can run: inspect denials, budgets and dependencies, then report them.',
                   root, requires_user=True)


def with_controller(report, state, installation, root):
    """After a skill upgrade every mutating command is refused until the change is acknowledged, so say that first."""
    recorded = state.get('controller')
    if (not recorded or recorded['engine_fingerprint'] == installation['engine_fingerprint']
            or report['argv'] and report['argv'][0] in READ_ONLY):
        return report
    if not report['argv']:
        return dict(report, note=report['note'] + ' The controller changed since this mission began, so commands that change state are '
                    'refused until controller-adopt, which needs the user to confirm the upgrade.')
    return _report('controller_adopt', ['controller-adopt', '--rationale', 'TEXT'],
                   'The controller changed since this mission began (' + recorded['version'] + ' to ' + installation['version']
                   + '). Adopt it only if the user upgraded the skill on purpose; then: ' + report['action'] + '.', root, requires_user=True)


def _shorter(note, contract, state, command):
    """Leave out what the same command just said, or what the agent has just typed; reports keep the whole note."""
    if command == 'criterion-review' and note.startswith(REVIEW_NOTE):
        return note[len(REVIEW_NOTE):].partition(JOIN_NOTE)[0].strip() or 'The last one that is ready.'
    if command == 'skeptic-record':
        from .panel import evaluate, gaps_text
        note = note.replace(gaps_text(contract, state), '')
        # The first vote is when the agent learns what to do with the others.
        return note if evaluate(contract, state)['current_votes'] < 2 else note.replace(VOTE_NOTE, '')
    return note


def print_hint(contract, state, root, command=None):
    """Stdout stays stable for parsers; the hint goes to stderr."""
    import shlex
    import sys
    report = next_action(contract, state, root)
    target = shlex.join(report['argv']) if report['argv'] else 'no command (' + report['action'] + ')'
    print('next (advisory): ' + target + ' -- ' + _shorter(report['note'], contract, state, command), file=sys.stderr)
