"""Mission initialization and dispatch of step commands."""
from pathlib import Path


def find_step(contract, identifier):
    for step in contract['steps']:
        if step['id'] == identifier:
            return step
    known = ', '.join(step['id'] for step in contract['steps'])
    raise ValueError('unknown step: ' + str(identifier) + '; contract steps: ' + known)


def require_mission_outside_outputs(contract, workspace, root):
    """Checkpoint writes would otherwise change a declared artifact forever."""
    if contract['schema_version'] != 3:
        return
    from .scope_check import outermost_root
    mission = outermost_root(root, workspace)
    for step in contract['steps']:
        exact = []
        if 'validation' in step:
            from .workspace_identity import declared_paths
            exact = sorted(declared_paths(step))
        for name in [*step['effects']['writes'], *step.get('watch', []), *exact]:
            target = (workspace / name).resolve()
            if mission == target or mission.is_relative_to(target):
                raise ValueError('mission directory ' + str(mission) + ' is inside declared path ' + name
                                 + '; choose a mission directory outside declared outputs and watched inputs')
            if target.is_relative_to(mission):
                raise ValueError('declared path ' + name + ' is inside the mission directory ' + str(mission)
                                 + '; the controller owns those files, so leave mission setup out of the steps')


def preflight_init(contract, args, root):
    """Refuse a bad init before the mission directory and its lock exist."""
    from .contract import validate_allowed_paths
    from .storage import require_readable_size
    workspace = Path(args.workspace or Path.cwd()).resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError('workspace must be directory')
    require_readable_size(contract)
    validate_allowed_paths(contract, workspace)
    require_mission_outside_outputs(contract, workspace, root)
    if 'request' in contract or args.contract_review is not None:
        from .request_text import read_review
        read_review(contract, args.contract_review, root, args.contract, args.workspace)
    lineage = None
    if contract['schema_version'] == 3 and 'revision' in contract:
        from .revisions import parent_snapshots
        lineage = parent_snapshots(contract, root, workspace)
    return workspace, lineage


def init_mission(contract, state, args, root):
    from .publication import digest
    from .settings import MAX_STATE_BYTES
    from .storage import atomic
    from .store import read_bounded
    import json
    import os
    workspace, lineage = preflight_init(contract, args, root)
    destination = root / 'contract.json'
    if os.path.lexists(destination):
        if destination.is_symlink():
            raise ValueError('destination contract must not be a symlink')
        existing = json.loads(read_bounded(destination, MAX_STATE_BYTES)[0].decode('utf-8-sig'))
        if existing != contract:
            raise ValueError('destination contract differs; use a new mission directory')
    else:
        atomic(destination, contract)
    state['contract_hash'] = digest(contract)
    state['workspace'] = str(workspace)
    if any('validation' in step for step in contract['steps']):
        from .scope_check import mission_relative
        state['validation_mission'] = mission_relative(root, workspace)
    if args.contract_review is not None:
        from .request_text import read_review
        state['contract_review'] = read_review(contract, args.contract_review)
    state['approved_steps'] = {}
    if contract['schema_version'] == 3:
        from .guidance import installation_identity
        identity = installation_identity()
        state['controller'] = {'version': identity['version'], 'engine_fingerprint': identity['engine_fingerprint']}
    from .discipline import is_strict
    if is_strict(contract) or lineage is not None:
        from .gate import begin_mission
        begin_mission(contract, state, workspace, lineage, root)


def step_transition(contract, state, args, path):
    from .approvals import record_decision
    from .budgets import step_budget_exhausted
    from .lifecycle_start import start_step
    from .lifecycle_stop import block_step
    from .lifecycle_verify import assess_step, verify_step
    from .publication import now
    step = find_step(contract, args.step)
    entry = state['steps'].setdefault(args.step, {})
    if state.get('stop_reason') == 'done_verified':
        if args.command != 'start' or not args.revalidate or contract['schema_version'] != 3:
            if contract['schema_version'] != 3:
                raise ValueError('mission is done_verified; to check it again run resume, which reopens every step for checks only; new work '
                                 'needs a new mission')
            if args.command == 'prove' and (entry.get('discipline_outcome') or {}).get('red_green') == 'unconfirmed':
                from .coverage import verification_is_current
                if verification_is_current(step, state):
                    raise ValueError('mission is done_verified, and prove comes before finish. Report red/green of step ' + step['id']
                                     + ' as unconfirmed')
            raise ValueError('mission is done_verified; a step a later change made stale reopens alone with start --step ID '
                             '--revalidate, new work needs a new mission, and resume reopens every step')
        from .lifecycle_start import reopen_finished_mission
        reopen_finished_mission(contract, step, state, path)
    elif state.get('stop_reason'):
        if entry.get('approval_denied'):
            from .approvals import denied_text
            raise ValueError('mission stopped as ' + str(state['stop_reason']) + '. ' + denied_text([args.step]))
        raise ValueError('resume mission first (stopped as ' + str(state['stop_reason']) + ')')
    if args.command == 'start':
        return start_step(contract, state, step, entry, args, path)
    if args.command in ('approve', 'deny'):
        record_decision(contract, step, state, args.command, args.digest, args.rationale, now())
        if args.command == 'deny' and step_budget_exhausted(contract, state):
            state['stop_reason'] = 'blocked'
    elif args.command == 'block':
        block_step(contract, state, step, entry, args, Path(path).parent.parent if path else None)
    elif args.command == 'assess':
        assess_step(contract, state, step, entry, args)
    elif args.command == 'red':
        from .test_first import record_red
        return record_red(contract, state, step, entry)
    elif args.command == 'test-first-note':
        from .test_first import record_note
        record_note(contract, step, entry, args)
    elif args.command == 'prove':
        from .base_proof import prove
        prove(contract, state, step, entry, Path(path).parent.parent)
    else:
        verify_step(contract, state, step, entry, args, path)
    return None
