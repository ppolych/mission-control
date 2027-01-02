"""Read-only continuation hints; never confer execution authority."""
import os
from pathlib import Path
from .settings import VERSION


def installation_identity():
    from .cache import engine_fingerprint
    return {'version': VERSION,
            'cli': str(Path(__file__).resolve().parents[1] / 'mission.py'),
            'engine_fingerprint': engine_fingerprint()}


def with_controller(report, state, installation, root):
    """After a skill upgrade every mutating command is refused until the change is acknowledged, so say that first."""
    from .next_action import READ_ONLY, _report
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


def new_work(root):
    """Where the next mission goes, because one directory holds one mission and its evidence is kept."""
    import shlex
    while (root.resolve().parent / 'contract.json').is_file():
        root = root.parent if root.parent.name else root.resolve().parent
    number = 2
    while os.path.lexists(str(root) + '-' + str(number)):
        number += 1
    name = shlex.quote(str(root) + '-' + str(number))
    return ('New work needs its own mission: keep this one, write the draft in ' + name + ' and give --mission ' + name
            + ' to init and every later command.')


def occupied(root, path):
    """Why init refuses a directory that already has a checkpoint, and the way on."""
    import json
    from .fsio import read_bounded
    from .reports import goal_review_status
    from .settings import MAX_STATE_BYTES
    try:
        state = json.loads(read_bounded(path, MAX_STATE_BYTES)[0].decode('utf-8-sig'))
        if state.get('stop_reason') == 'done_verified' and goal_review_status(state) == 'pass':
            return 'already initialized, and that mission is finished. ' + new_work(root)
        if isinstance(state['steps'], dict):
            return 'already initialized; handoff --compact shows where that mission stands and its next command'
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return 'already initialized or checkpoint entry requires recovery'


def step_guidance(contract, state, step, active_step_present=None):
    from .budgets import attempts_per_step, mission_attempts
    from .recovery import requires_recovery, starts_again
    entry = state['steps'].get(step['id'], {})
    status = entry.get('status', 'pending')
    dependencies = [name for name in step.get('depends_on', [])
                    if state['steps'].get(name, {}).get('status') != 'completed']
    missing = [i for i, check in enumerate(step['verify'])
               if isinstance(check, dict) and str(i) not in entry.get('manual', {})]
    unresolved = [i for i in range(len(step['verify']))
                  if entry.get('manual', {}).get(str(i), {}).get('verdict') == 'unverified']
    exhausted = (entry.get('budget_exhausted') or entry.get('attempts', 0) >= attempts_per_step(contract)
                 or state['attempts'] >= mission_attempts(contract))
    if entry.get('approval_denied'):
        action = 'respect_denial'
    elif state.get('stop_reason'):
        action = 'inspect_stop_reason'
    elif requires_recovery(contract, step, entry):
        action = 'inspect_recovery'
    elif status == 'awaiting_approval':
        action = 'wait_for_approval'
    elif status == 'in_progress':
        action = active_action(contract, state, step, entry, missing, unresolved)
    elif status == 'completed':
        action = 'inspect_goal_coverage'
    elif dependencies:
        action = 'complete_dependencies'
    elif (active_step_present if active_step_present is not None else
          any(value.get('status') == 'in_progress' for value in state['steps'].values())):
        action = 'complete_active_step'
    elif entry.get('needs_revalidation') and not starts_again(contract, state, step, entry):
        action = 'inspect_then_revalidate'
    elif exhausted:
        action = 'inspect_budget'
    else:
        action = 'inspect_then_start'
    return {'missing_assessments': missing, 'unverified_assessments': sorted(set(unresolved)),
            'blocked_dependencies': dependencies, 'suggested_action': action,
            'retry_authorized': False}

def active_action(contract, state, step, entry, missing, unresolved):
    from .approvals import has_approval, requires_approval
    if requires_approval(contract, step) and not has_approval(contract, step, state, revalidate=entry.get('revalidating', False)):
        return 'inspect_approval'
    if 'validation' in step and entry.get('manual'):
        from .publication import digest
        from .validation_identity import snapshot
        try:
            binding = digest(snapshot(step, state))
        except (OSError, ValueError, RuntimeError):
            return 'inspect_validation'
        unresolved.extend(int(index) for index, assessment in entry['manual'].items()
                          if index.isdecimal() and assessment.get('validation_digest') != binding)
    return 'assess' if missing or unresolved else 'verify'
