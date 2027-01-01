import hashlib, json, re
from pathlib import Path


def requires_approval(contract, step):
    return contract.get('mode', 'autonomous') == 'controlled' and (
        step.get('needs_approval', False) or step.get('risk', 'low') == 'high')


def validate_policy(contract):
    if contract.get('mode', 'autonomous') not in ('controlled', 'autonomous'):
        raise ValueError('mode must be controlled or autonomous')
    for step in contract.get('steps', []):
        if not isinstance(step, dict):
            continue  # The existing structural validator owns this error.
        if step.get('risk', 'low') not in ('low', 'medium', 'high'):
            raise ValueError('risk must be low, medium or high')
        if type(step.get('needs_approval', False)) is not bool:
            raise ValueError('needs_approval must be a boolean')
        if 'commands' in step:
            commands = step['commands']
            if not isinstance(commands, list):
                raise ValueError('commands must be an array of exact argv arrays')
            for argv in commands:
                if (not isinstance(argv, list) or not argv
                        or not all(isinstance(arg, str) and '\x00' not in arg for arg in argv)
                        or not argv[0].strip()):
                    raise ValueError('invalid command argv')
        if requires_approval(contract, step):
            if 'commands' not in step:
                raise ValueError('controlled gated steps require explicit commands ([] for no commands)')
            if not isinstance(step.get('description'), str) or not step['description'].strip():
                raise ValueError('controlled gated steps require a nonblank description')


def valid_digest(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def validate_approval_state(state, contract):
    approved = state.get('approved_steps', {})
    if not isinstance(approved, dict):
        raise ValueError('invalid approved_steps mapping')
    ids = {step['id'] for step in contract['steps']}
    def valid_record(record):
        return (isinstance(record, dict) and valid_digest(record.get('digest'))
                and valid_request_id(record)
                and all(isinstance(record.get(key), str) and record[key].strip()
                        for key in ('timestamp', 'rationale')))
    for identifier, record in approved.items():
        if identifier not in ids or not valid_record(record):
            raise ValueError('invalid step approval record')
    for step in contract['steps']:
        entry = state['steps'].get(step['id'], {})
        if 'approval_denied' in entry and type(entry['approval_denied']) is not bool:
            raise ValueError('invalid approval_denied flag')
        if entry.get('approval_denied'):
            if (entry.get('status') != 'blocked' or step['id'] in approved
                    or not valid_record(entry.get('approval_denial'))):
                raise ValueError('denied steps must stay blocked with a denial record and no approval')
        if entry.get('status') == 'awaiting_approval':
            request = entry.get('approval_request')
            watches = step.get('watch', []) if contract['schema_version'] == 3 else []
            if (not requires_approval(contract, step) or not isinstance(request, dict)
                    or request.get('status') != 'awaiting_approval'
                    or json.dumps(request.get('step'), sort_keys=True) != json.dumps(step, sort_keys=True)
                    or type(request.get('revalidate')) is not bool
                    or not isinstance(request.get('workspace'), str)
                    or not Path(request['workspace']).is_absolute()
                    or request['workspace'] != state.get('workspace')
                    or (not watches and 'inputs' in request)
                    or (watches and (not isinstance(request.get('inputs'), dict) or set(request['inputs']) != set(watches)))
                    or not valid_request_id(request)
                    or request.get('digest') != approval_digest(contract, step, request['workspace'], request.get('inputs'), request)):
                raise ValueError('invalid pending approval request')


def valid_request_id(record):
    # Older checkpoints predate per-request identities.
    if 'revalidate' in record and type(record['revalidate']) is not bool:
        return False
    return 'request_id' not in record or (valid_digest(record['request_id']) and 'revalidate' in record)


def approval_digest(contract, step, workspace, inputs=None, request=None):
    from .observations import watched_inputs
    # Bind the entire frozen contract (including mode, constraints, commands,
    # risks and verify criteria) AND the pinned workspace, not just a step ID.
    payload = {'contract': contract, 'step_id': step['id'], 'workspace': workspace}
    if request and 'request_id' in request:
        payload.update(request_id=request['request_id'], revalidate=request['revalidate'])
    if contract['schema_version'] == 3 and step.get('watch'):
        payload['inputs'] = watched_inputs(contract, step, workspace) if inputs is None else inputs
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def has_approval(contract, step, state, *, revalidate=False):
    record = state.get('approved_steps', {}).get(step['id'], {})
    if record.get('revalidate') and not revalidate:
        return False
    return record.get('digest') == approval_digest(contract, step, state.get('workspace'), request=record)


def denied_text(names):
    return ('The user denied ' + ', '.join(names) + '. Resuming or retrying does not lift that; it needs a contract the user agrees to, '
            'published with revise.')


def require_approval(contract, step, state, revalidate=False):
    """Refuse gated active work whose approval no longer covers it, and name the way that leaves other steps alone."""
    if requires_approval(contract, step) and not has_approval(contract, step, state, revalidate=revalidate):
        from .recovery import step_flag
        raise ValueError('step approval missing or stale, because something it covered changed. Run block' + step_flag(step['id'])
                         + ' --reason TEXT and follow the next hint, which leads back to an approval request; resume would reopen every step')


def validate_approval_workspace(state):
    """A reviewed canonical path must still resolve to that same workspace."""
    value = state.get('workspace')
    if not isinstance(value, str) or not value:
        raise ValueError('pinned workspace unavailable; resume legacy state first')
    workspace = Path(value)
    try:
        if not workspace.is_absolute() or not workspace.is_dir() or workspace.resolve(strict=True) != workspace:
            raise ValueError('pinned workspace unavailable or redirected; inspect before recovery')
    except (OSError, RuntimeError) as error:
        raise ValueError('pinned workspace unavailable or redirected; inspect before recovery') from error


def request_approval(contract, step, state, revalidate):
    from secrets import token_hex
    from .observations import readable_observations, watched_inputs
    inputs = watched_inputs(contract, step, state['workspace'])
    readable_observations(inputs)
    entry = state['steps'].setdefault(step['id'], {})
    pending = entry.get('approval_request', {})
    if (entry.get('status') == 'awaiting_approval' and pending['revalidate'] == revalidate
            and pending['workspace'] == state['workspace'] and pending.get('inputs', {}) == inputs):
        return pending
    request = {'status': 'awaiting_approval', 'step': step, 'request_id': token_hex(32),
               'workspace': state['workspace'], 'revalidate': revalidate}
    request['digest'] = approval_digest(contract, step, state['workspace'], inputs, request)
    if inputs:
        request['inputs'] = inputs
    entry.setdefault('attempts', 0)
    entry['status'] = 'awaiting_approval'
    entry['approval_request'] = request
    state.setdefault('approved_steps', {}).pop(step['id'], None)
    return request


def request_is_current(contract, step, state):
    """Whether the user can still approve what the pending request shows."""
    request = state['steps'][step['id']]['approval_request']
    return request['digest'] == approval_digest(contract, step, state.get('workspace'), None, request)


def record_decision(contract, step, state, verdict, supplied_digest, rationale, timestamp):
    entry = state['steps'].get(step['id'], {})
    request = entry.get('approval_request', {})
    expected = approval_digest(contract, step, state.get('workspace'),
                               request.get('inputs') if verdict == 'deny' else None, request)
    if (not requires_approval(contract, step) or entry.get('status') != 'awaiting_approval'
            or request.get('digest') != expected or supplied_digest != expected
            or request.get('step') != step or request.get('workspace') != state.get('workspace')):
        raise ValueError('decision requires the current presented approval request and --digest; if the user '
                         'answered this one, a watched input changed since: follow the next hint of handoff --compact, which prints a new request')
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError('decision requires explicit user approval/denial and nonblank --rationale')
    if verdict == 'approve':
        validate_approval_workspace(state)
    record = {'digest': expected, 'timestamp': timestamp, 'rationale': rationale}
    record['revalidate'] = request['revalidate']
    if 'request_id' in request:
        record['request_id'] = request['request_id']
    if request.get('inputs'):
        record['inputs'] = request['inputs']
    entry.pop('approval_request', None)
    if verdict == 'approve':
        state.setdefault('approved_steps', {})[step['id']] = record
        entry['status'] = 'pending'
    else:
        state.setdefault('approved_steps', {}).pop(step['id'], None)
        entry.update(status='blocked', approval_denied=True, needs_revalidation=False,
                     diagnosis='user_denied: ' + rationale, approval_denial=record)


def exhaustion_reason(state):
    return 'blocked' if any(e.get('approval_denied') for e in state['steps'].values()) else 'budget_exhausted'

