"""Reserving a step attempt, including every start refusal."""
from pathlib import Path


def start_step(contract, state, step, entry, args, path):
    from .approvals import exhaustion_reason, has_approval, request_approval, requires_approval, validate_approval_workspace
    from .budgets import attempts_per_step, mission_attempts, step_budget_exhausted
    from .discipline import is_strict
    from .journal import commit_state
    from .observations import artifact_observations, readable_observations, watched_inputs
    from .publication import now
    import json
    schema3 = contract['schema_version'] == 3
    if schema3:
        from .recovery import requires_recovery
        validate_approval_workspace(state)
        if requires_recovery(contract, step, entry):
            raise ValueError(recovery_needed(contract, state, step, entry))
    def refuse_out_of_order():
        active = next((name for name, value in state['steps'].items() if value.get('status') == 'in_progress'), None)
        if active == step['id']:
            raise ValueError('step ' + active + ' is already active; continue it, then verify')
        if active:
            raise ValueError('another step active: ' + active + '; verify or block it first')
        unfinished = [name for name in step.get('depends_on', []) if state['steps'].get(name, {}).get('status') != 'completed']
        if unfinished:
            raise ValueError('dependency incomplete: ' + ', '.join(unfinished))
    if entry.get('approval_denied'):
        refuse_out_of_order()
        # A repeated refusal changes nothing, so it must not grow the journal.
        if step_budget_exhausted(contract, state):
            state['stop_reason'] = 'blocked'
            state['last_update'] = now()
            commit_state(path, state, contract, args)
        return 1
    # A later step may change files an earlier completed step declared. Rerunning
    # that step's checks refreshes its receipt; it reopens no other step.
    from .recovery import may_start_again, step_flag
    stale = args.revalidate and schema3 and entry.get('status') == 'completed' and not entry.get('needs_revalidation')
    if stale:
        from .coverage import verification_is_current
        if verification_is_current(step, state):
            raise ValueError('verification is current; nothing to revalidate' + way_on(contract, state, path))
        # Keep it a checks-only revalidation through an approval request, approve or block; verify clears it.
        entry['needs_revalidation'] = True
    elif args.revalidate and not entry.get('needs_revalidation'):
        refuse_out_of_order()
        raise ValueError('no interrupted or completed work to revalidate' + (
            '; run start' + step_flag(step['id']) + ' without --revalidate' if entry.get('status') != 'completed' else ''))
    if entry.get('needs_revalidation') and not args.revalidate and not may_start_again(contract, step, entry):
        raise ValueError('inspect prior work and start --revalidate first')
    if entry.get('status') == 'completed' and not stale:
        raise ValueError('step already completed' + way_on(contract, state, path))
    refuse_out_of_order()
    if not args.revalidate and state['attempts'] >= mission_attempts(contract):
        state['stop_reason'] = 'max_iterations'
        state['last_update'] = now()
        commit_state(path, state, contract, args)
        return 1
    if not args.revalidate and entry.get('attempts', 0) >= attempts_per_step(contract):
        changed = not entry.get('budget_exhausted')
        entry['budget_exhausted'] = True
        if step_budget_exhausted(contract, state):
            state['stop_reason'] = exhaustion_reason(state)
            changed = True
        if changed:
            state['last_update'] = now()
            commit_state(path, state, contract, args)
        return 1
    if schema3 or requires_approval(contract, step):
        validate_approval_workspace(state)
    if requires_approval(contract, step) and not has_approval(contract, step, state, revalidate=args.revalidate):
        request = request_approval(contract, step, state, args.revalidate)
        state['last_update'] = now()
        commit_state(path, state, contract, args)
        print(json.dumps(request, indent=2))
        return 3
    if entry.get('manual') or entry.get('evidence'):
        entry.setdefault('history', []).append({'manual': entry.get('manual', {}), 'evidence': entry.get('evidence', []), 'timestamp': now()})
    entry['evidence'] = []
    if 'fast_validation' in entry:
        from .lifecycle_verify import archive_fast
        archive_fast(entry)
    entry.pop('failed_verification', None)
    if schema3 and not args.revalidate:
        entry['effect_baseline'] = artifact_observations(state['workspace'], step['effects']['writes'])
        readable_observations(entry['effect_baseline'])
        if is_strict(contract):
            entry.setdefault('first_effect_baseline', entry['effect_baseline'])
            if 'discipline_outcome' in entry:
                # New work needs its own outcome, also when an interruption lets checks alone complete it.
                entry.setdefault('history', []).append({'discipline_outcome': entry.pop('discipline_outcome'), 'timestamp': now()})
            from .scope_check import begin_step
            begin_step(contract, entry, state, Path(path).parent.parent if path else None)
        entry['input_baseline'] = watched_inputs(contract, step, state['workspace'])
        readable_observations(entry['input_baseline'])
    elif schema3 and is_strict(contract) and 'discipline_outcome' not in entry:
        # Checks alone may complete work that never passed. Its interruption was carried, so only new changes count here.
        from .scope_check import begin_step
        begin_step(contract, entry, state, Path(path).parent.parent if path else None)
    entry['context'] = args.context
    entry['manual'] = {}
    entry['status'] = 'in_progress'
    entry['revalidating'] = args.revalidate
    if args.revalidate:
        entry['revalidations'] = entry.get('revalidations', 0) + 1
    else:
        entry.pop('attempt_interrupted', None)
        entry['needs_revalidation'] = False
        entry['attempts'] = entry.get('attempts', 0) + 1
        state['attempts'] += 1
    return None


def way_on(contract, state, path):
    """An agent that is told only that nothing is left here spends further calls to find out where to go."""
    import shlex
    from .next_action import next_action
    following = next_action(contract, state, Path(path).parent.parent if path else None)
    return '; the next command is ' + shlex.join(following['argv']) if following['argv'] else ''


def way_to_start(contract, state, step, entry):
    """The command that makes this step active, which depends on how its last attempt ended."""
    from .recovery import requires_recovery, starts_again, step_flag
    if contract['schema_version'] == 3 and requires_recovery(contract, step, entry):
        return recovery_needed(contract, state, step, entry)
    checks_only = entry.get('status') == 'completed' or entry.get('needs_revalidation') and not starts_again(contract, state, step, entry)
    first = [name for name, value in state['steps'].items() if value.get('status') == 'in_progress']
    first = first or [name for name in step.get('depends_on', []) if state['steps'].get(name, {}).get('status') != 'completed']
    return (('finish step ' + first[0] + ' first, then ' if first else '')
            + 'start' + step_flag(step['id']) + (' --revalidate' if checks_only else ''))


def reopen_finished_mission(contract, step, state, path):
    """Reopen a finished mission for one stale step; the caller commits only if start succeeds."""
    from .coverage import verification_is_current
    if state['steps'].get(step['id'], {}).get('status') != 'completed' or verification_is_current(step, state):
        raise ValueError('verification is current; nothing to revalidate' + way_on(contract, state, path))
    if 'goal_review' in state:
        state.setdefault('goal_review_history', []).append(state.pop('goal_review'))
    state['stop_reason'] = None


def recovery_needed(contract, state, step, entry):
    from .recovery import joined_retry, step_flag
    named = step_flag(step['id'])
    joined = joined_retry(contract, state, step, entry)
    return ('interrupted work needs reconciliation before retry or revalidation: recovery' + named
            + ' shows the report and its digest, then recover' + named + ' --digest DIGEST --resolution '
            'completed|not_applied|applied_incorrect|partial|unknown --rationale TEXT (references/evidence-recovery.md)'
            + ('. ' + joined if joined else ''))
