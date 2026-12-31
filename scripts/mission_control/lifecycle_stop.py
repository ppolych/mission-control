"""Finishing, reviewing, stopping and resuming a mission, and blocking a step."""
from pathlib import Path


def finish_mission(contract, state):
    from .approvals import validate_approval_workspace
    from .coverage import coverage_report, revalidation_hint, stale_steps
    if state.get('stop_reason') not in (None, 'done_verified'):
        raise ValueError('resume before finish')
    if any(state['steps'].get(step['id'], {}).get('status') != 'completed' for step in contract['steps']):
        raise ValueError('incomplete steps')
    if contract['schema_version'] == 3:
        validate_approval_workspace(state)
        if not coverage_report(contract, state)['all_supported']:
            detail = '; ' + revalidation_hint(contract, state) if stale_steps(contract, state) else ''
            raise ValueError('acceptance coverage is unmet, unverified or stale' + detail)
    if state.get('stop_reason') == 'done_verified':
        print_goal_review_notice(state)
        return 0
    state['stop_reason'] = 'done_verified'
    return None


def print_goal_review_notice(state):
    from .reports import goal_review_status
    if goal_review_status(state) == 'missing':
        print('done_verified: steps verified. Required next: inspect the combined outcome against '
              'the original goal and record goal-review --verdict pass|fail --rationale TEXT.')
    print_unconfirmed(state)


def unconfirmed_reason(outcome):
    from .provenance import bounded_label
    notes = outcome.get('test_first_notes')
    return bounded_label(notes[-1]['reason'] if notes else str(outcome.get('revalidation_reason', 'no reason recorded')), 300)


def print_unconfirmed(state):
    outcomes = {name: entry.get('discipline_outcome') or {} for name, entry in state['steps'].items()}
    names = [name + ' (' + unconfirmed_reason(outcome) + ')' for name, outcome in outcomes.items()
             if outcome.get('red_green') == 'unconfirmed']
    if names:
        print('Report in the final message: red/green unconfirmed for ' + ', '.join(names) + '.')
    not_red = [name for name, entry in state['steps'].items()
               if (entry.get('discipline_outcome') or {}).get('base_proof') == 'not_red']
    if not_red:
        print('Report in the final message: the tests of ' + ', '.join(not_red) + ' also passed without the '
              'implementation (prove), so they do not show that it works.')
    uncounted = [name for name, entry in state['steps'].items()
                 if ((entry.get('discipline_outcome') or {}).get('tests') or {}).get('tier') == 'uncounted']
    if uncounted:
        print('Report in the final message: tests were not counted for ' + ', '.join(uncounted)
              + '; status shows each uncounted_reason.')


def record_goal_review(contract, state, args):
    from .approvals import validate_approval_workspace
    from .coverage import coverage_report, revalidation_hint, stale_steps
    from .publication import now
    incomplete = any(state['steps'].get(step['id'], {}).get('status') != 'completed' for step in contract['steps'])
    if state.get('stop_reason') != 'done_verified' or incomplete:
        raise ValueError('goal-review requires successful finish')
    if not args.verdict or not args.rationale or not args.rationale.strip():
        raise ValueError('goal-review requires --verdict and nonblank --rationale')
    if contract['schema_version'] == 3 and args.verdict == 'pass':
        validate_approval_workspace(state)
        if not coverage_report(contract, state)['all_supported']:
            raise ValueError('acceptance evidence changed; cannot record a passing goal review')
        from .panel import require_for_pass
        require_for_pass(contract, state, Path(args.mission) if getattr(args, 'mission', None) else None)
    if 'goal_review' in state:
        state.setdefault('goal_review_history', []).append(state['goal_review'])
    state['goal_review'] = {'verdict': args.verdict, 'rationale': args.rationale, 'timestamp': now(),
                            'goal': contract['mission'], 'contract_hash': state['contract_hash']}
    if getattr(args, 'host_metadata', None):
        from .provenance import attach
        from .publication import digest
        attach(state['goal_review'], args.host_metadata, digest([state['contract_hash'], state['steps'],
                                                               state.get('acceptance_reviews'), state.get('acceptance_panel')]))
    if args.verdict == 'fail':
        state['stop_reason'] = 'blocked'


def stop_mission(state, args):
    from .lifecycle_rules import OPERATOR_STOP_REASONS
    if state.get('stop_reason'):
        raise ValueError('resume before changing stop reason')
    if args.reason not in OPERATOR_STOP_REASONS:
        raise ValueError('stop needs --reason with one of: ' + ', '.join(OPERATOR_STOP_REASONS))
    state['stop_reason'] = args.reason


def resume_mission(contract, state, args, root=None):
    from .discipline import is_strict
    from .publication import now
    stopped = state.get('stop_reason')
    rationale = args.rationale.strip() if args.rationale else None
    if stopped == 'human_abort' and not rationale:
        raise ValueError('human_abort requires resume --rationale recording the explicit user decision to continue')
    if 'workspace' not in state:
        if not args.workspace:
            raise ValueError('legacy checkpoint: resume --workspace PATH to pin workspace')
        workspace = Path(args.workspace).resolve(strict=True)
        if not workspace.is_dir():
            raise ValueError('workspace must be directory')
        state['workspace'] = str(workspace)
    elif args.workspace:
        raise ValueError('workspace already pinned')
    if 'goal_review' in state:
        state.setdefault('goal_review_history', []).append(state.pop('goal_review'))
    if rationale or stopped in ('human_abort', 'human_paused'):
        state.setdefault('resume_history', []).append({'stopped_by': stopped, 'rationale': rationale, 'timestamp': now()})
    state['stop_reason'] = None
    definitions = {step['id']: step for step in contract['steps']}
    for identifier, entry in state['steps'].items():
        if entry.get('approval_denied'):
            continue
        if is_strict(contract):
            from .scope_check import interrupt_attempt
            interrupt_attempt(definitions[identifier], entry, state, root)
        if contract['schema_version'] == 3 and entry.get('status') == 'in_progress' and not entry.get('revalidating'):
            safe = definitions[identifier].get('retry', 'inspect') == 'safe'
            entry['attempt_interrupted' if safe else 'recovery_required'] = True
        entry.setdefault('history', []).append({'evidence': entry.get('evidence', []),
                                                'manual': entry.get('manual', {}), 'timestamp': now()})
        entry['needs_revalidation'] = entry.get('status') in ('completed', 'in_progress') or entry.get('needs_revalidation', False)
        entry['status'] = 'pending'
        entry['evidence'] = []
        if 'fast_validation' in entry:
            from .lifecycle_verify import archive_fast
            archive_fast(entry)
        entry['manual'] = {}
        entry.pop('approval_request', None)
    state['resume_note'] = 'Revalidate completed work; inspect interrupted actions before retrying.'


def block_step(contract, state, step, entry, args, root=None):
    from .discipline import is_strict
    if entry.get('status') != 'in_progress':
        raise ValueError('block requires the active step; use resume to reopen completed work')
    if not args.reason or not args.reason.strip():
        raise ValueError('block requires a nonempty --reason')
    if is_strict(contract):
        from .scope_check import interrupt_attempt
        interrupt_attempt(step, entry, state, root)
    entry['status'] = 'blocked'
    entry['diagnosis'] = args.reason
    # Checks alone could not complete a strict step that never passed, so its reconciliation may have been wrong.
    unproven = is_strict(contract) and 'discipline_outcome' not in entry
    if (contract['schema_version'] == 3 and step.get('retry', 'inspect') == 'inspect'
            and (not entry.get('revalidating') or unproven)):
        entry['recovery_required'] = True
    elif unproven and entry.get('revalidating') and step['effects']['writes'] and Path(state['workspace']).is_dir():
        from .discipline import changed_writes
        if not changed_writes(step, entry, state['workspace']):
            # A safe step needs no reconciliation, and checks cannot pass work that was never done: start it again.
            entry['needs_revalidation'] = False
