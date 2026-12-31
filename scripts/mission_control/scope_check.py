"""Observe changes outside declared writes; git shows that a path changed, never who changed it."""
from pathlib import Path
import re

from .git_read import GitError, null_separated, repository_prefix, run_git, text
from .settings import MAX_SCOPE_PATHS

STATUSES = ('open', 'stated_mine', 'stated_not_mine')
DISPOSITIONS = {'mine': 'stated_mine', 'not_mine': 'stated_not_mine', 'unknown': 'open'}
OWNERSHIP = 'unverified'
PUBLICATION_LOCK = re.compile(r'\.mission-migration-[0-9a-f]+\.lock')


def covered(name, declared):
    """Component-wise: 'app' covers 'app/x' but never 'application'. './src' and 'src//a' mean 'src' and 'src/a'."""
    import posixpath
    for path in declared:
        path = posixpath.normpath(path)
        if path != '.' and (name == path or name.startswith(path + '/')):
            return True
    return False


def path_digest(workspace, name):
    import os
    from .observations import observe_artifact
    from .publication import digest
    path = name.rstrip('/')
    try:
        # The target is the content git keeps for a link; it is read, never followed.
        return digest({'status': 'link', 'target': os.readlink(os.path.join(workspace, path))})
    except OSError:
        return digest(observe_artifact(workspace, path, listed=True))


def mission_relative(root, workspace):
    if root is None:
        return None
    try:
        return str(Path(root).resolve().relative_to(Path(workspace).resolve()))
    except ValueError:
        return None


def excluded(name, mission):
    return bool(mission) and (name.rstrip('/') == mission or name.startswith(mission + '/'))


def snapshot(workspace, root):
    """Dirty paths and HEAD now; any failure is reported as unavailable, never as clean."""
    try:
        prefix = repository_prefix(workspace)
        head = text(run_git(workspace, 'rev-parse', '--verify', '-q', 'HEAD', ok=(0, 1))) or None
        items = null_separated(run_git(workspace, 'status', '--porcelain=v1', '-z', '--untracked-files=all',
                                       '--no-renames', '--ignore-submodules=dirty', '--', '.'))
    except GitError as error:
        return {'status': 'unavailable', 'reason': str(error)}
    if len(items) > MAX_SCOPE_PATHS:
        return {'status': 'unavailable', 'reason': 'more than ' + str(MAX_SCOPE_PATHS) + ' changed paths'}
    mission = mission_relative(root, workspace)
    paths = {}
    for item in items:
        name = item[3:]
        name = name[len(prefix):] if name.startswith(prefix) else name
        if not excluded(name, mission):
            paths[name] = path_digest(workspace, name)
    return {'status': 'available', 'head': head, 'prefix': prefix, 'paths': paths}


def committed_paths(workspace, before, after, prefix):
    names = null_separated(run_git(workspace, 'diff', '--name-only', '-z', '--no-renames', '--ignore-submodules=none', '--no-ext-diff',
                                   before, after, '--', '.'))
    return [name[len(prefix):] if name.startswith(prefix) else name for name in names]


def compare(start, end, declared, workspace, root):
    """Return the scope result; every observed path keeps ownership unverified."""
    for value in (start, end):
        if not value or value.get('status') != 'available':
            reason = value.get('reason') if value else 'no snapshot at start'
            return {'status': 'unavailable', 'reason': reason, 'observed': []}
    moved = start['head'] != end['head']
    extra = []
    if moved:
        if not end['head']:
            return {'status': 'unavailable', 'reason': 'HEAD vanished during the step', 'observed': []}
        try:
            # The first commit of a repository is compared with the empty tree.
            before = start['head'] or text(run_git(workspace, 'hash-object', '-t', 'tree', '--stdin'))
            extra = committed_paths(workspace, before, end['head'], start['prefix'])
        except GitError as error:
            return {'status': 'unavailable', 'reason': str(error), 'observed': []}
    mission = mission_relative(root, workspace)
    observed = []
    for name in sorted(set(start['paths']) | set(end['paths']) | set(extra)):
        if covered(name, declared) or excluded(name, mission):
            continue
        in_commit = name in extra
        if start['paths'].get(name) == end['paths'].get(name) and not in_commit:
            continue
        if not start['head'] and in_commit and start['paths'].get(name) == path_digest(workspace, name):
            continue
        doubts = (['already_dirty_before_step'] if name in start['paths'] else []) + (['head_moved_during_step'] if moved else [])
        observed.append({'path': name, 'digest': end['paths'].get(name) or path_digest(workspace, name),
                         'ownership': OWNERSHIP, 'doubts': doubts})
    return {'status': 'performed', 'head_moved': moved, 'observed': observed}


def merge_observations(state, step_id, observed):
    records = state.setdefault('scope_observations', {}) if observed else state.get('scope_observations', {})
    for item in observed:
        record = records.get(item['path'], {'notes': []})
        if record.get('digest') != item['digest']:
            record.update(status='open', digest=item['digest'])
        record.update(step=step_id, ownership=OWNERSHIP, doubts=item['doubts'])
        records[item['path']] = record


def begin_step(entry, state, root):
    entry['scope_start'] = snapshot(state['workspace'], root)


def interrupt_attempt(step, entry, state, root):
    """Keep what an unfinished attempt changed outside its writes, because the next attempt takes a new snapshot."""
    if entry.get('status') != 'in_progress' or entry.get('revalidating') or 'scope_start' not in entry:
        return
    start = entry['scope_start']
    result = compare(start, snapshot(state['workspace'], root), step['effects']['writes'], state['workspace'], root)
    names = None
    if result['status'] == 'performed':
        names = [item['path'] for item in result['observed']]
        if not names:
            return
        start = dict(start, paths={name: value for name, value in start['paths'].items() if name in names})
    entry.setdefault('scope_carried', []).append({'start': start, 'paths': names})


def observe_attempts(step, entry, workspace, root):
    """The active attempt, plus changes of interrupted attempts that are still there; None in paths means all."""
    declared = step['effects']['writes']
    end = snapshot(workspace, root)
    result = {'status': 'performed', 'head_moved': False, 'observed': []}
    if entry.get('status') == 'in_progress':
        result = compare(entry.get('scope_start'), end, declared, workspace, root)
    settled = {}
    for item in entry.get('scope_carried', []) if result['status'] == 'performed' else ():
        earlier = compare(item['start'], end, declared, workspace, root)
        if earlier['status'] != 'performed':
            return dict(earlier, reason='an interrupted attempt could not be observed: ' + earlier['reason'])
        found = {seen['path']: seen for seen in earlier['observed']}
        # The first attempt that changed a path decides, so putting the path back is not a new change.
        for name in found if item['paths'] is None else item['paths']:
            settled.setdefault(name, found.get(name))
    result['observed'] = ([seen for seen in result['observed'] if seen['path'] not in settled]
                          + [seen for seen in settled.values() if seen])
    result['observed'].sort(key=lambda seen: seen['path'])
    return result


def inherit_observations(parent_contract, parent, parent_root, state, root):
    """A revision started during an attempt keeps what that attempt changed outside its declared writes."""
    mission = mission_relative(root, state['workspace'])
    for step in parent_contract['steps']:
        entry = parent.get('steps', {}).get(step['id'], {})
        if 'scope_start' not in entry or entry.get('status') != 'in_progress' and not entry.get('scope_carried'):
            continue
        result = observe_attempts(step, entry, state['workspace'], parent_root)
        # Publishing the revision left its own directory and a persistent lock file beside it.
        merge_observations(state, step['id'], [item for item in result['observed'] if not excluded(item['path'], mission)
                                               and not PUBLICATION_LOCK.fullmatch(item['path'].rsplit('/', 1)[-1])])


def check_step(contract, state, step, entry, root):
    """Record what was seen before checks run; only a declared dedicated workspace can refuse."""
    result = observe_attempts(step, entry, state['workspace'], root)
    names = [item['path'] for item in result['observed']]
    if names and contract.get('workspace_isolation') == 'dedicated':
        raise ValueError('undeclared changes observed in a workspace declared dedicated: ' + ', '.join(names)
                         + '. Nothing was reverted; inspect them, then correct them or publish a contract revision.')
    merge_observations(state, step['id'], result['observed'])
    entry['scope_check'] = result


def current_status(record, name, workspace):
    """A statement only applies to the content it described."""
    return record['status'] if path_digest(workspace, name) == record['digest'] else 'open'


def scope_report(contract, state):
    workspace = state.get('workspace')
    records = state.get('scope_observations', {})
    observations = {name: dict(record, current_status=current_status(record, name, workspace)) for name, record in records.items()}
    checks = {step['id']: state['steps'].get(step['id'], {}).get('scope_check', {'status': 'not_performed', 'reason': 'step not verified'})
              for step in contract['steps']}
    return {'observations': observations, 'steps': checks,
            'open': sorted(name for name, record in observations.items() if record['current_status'] == 'open'),
            'notice': 'Records observed changes and recorded statements. It is not a sandbox and does not prove who made a change.'}


def record_note(contract, state, args):
    from .discipline import is_strict, nonblank
    from .publication import now
    if not is_strict(contract):
        raise ValueError('scope-note requires discipline: strict')
    record = state.get('scope_observations', {}).get(args.path)
    if record is None:
        raise ValueError('scope-note applies only to an observed path; see the scope report')
    rationale = args.rationale if nonblank(args.rationale) else args.reason
    if args.disposition not in DISPOSITIONS or not nonblank(rationale):
        raise ValueError('scope-note requires --disposition mine|not_mine|unknown and a nonblank --rationale (--reason is accepted too)')
    current = path_digest(state['workspace'], args.path)
    record['notes'].append({'disposition': args.disposition, 'rationale': rationale, 'digest': current,
                            'timestamp': now(), 'kind': 'recorded statement, not proof'})
    record.update(status=DISPOSITIONS[args.disposition], digest=current)


def validate_scope_state(state):
    records = state.get('scope_observations', {})
    if not isinstance(records, dict):
        raise ValueError('invalid scope observations')
    for record in records.values():
        if (not isinstance(record, dict) or record.get('status') not in STATUSES
                or not isinstance(record.get('digest'), str) or not isinstance(record.get('notes'), list)):
            raise ValueError('invalid scope observation')
    for entry in state['steps'].values():
        for key in ('scope_start', 'scope_check'):
            if key in entry and not isinstance(entry[key], dict):
                raise ValueError('invalid checkpoint scope record')
        carried = entry.get('scope_carried', [])
        if not isinstance(carried, list) or not all(
                isinstance(item, dict) and isinstance(item.get('start'), dict)
                and (item.get('paths') is None or isinstance(item['paths'], list)) for item in carried):
            raise ValueError('invalid carried scope record')
