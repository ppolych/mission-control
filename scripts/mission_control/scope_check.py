"""Observe changes outside declared writes; git shows that a path changed, never who changed it."""
import os
from pathlib import Path
import re

from .git_read import GitError, head_with, null_separated, run_git, text
from .settings import MAX_SCOPE_PATHS

STATUSES = ('open', 'stated_mine', 'stated_not_mine')
DISPOSITIONS = {'mine': 'stated_mine', 'not_mine': 'stated_not_mine', 'unknown': 'open'}
OWNERSHIP = 'unverified'
PUBLICATION_LOCK = re.compile(r'\.mission-migration-[0-9a-f]{64}\.lock')


def covered(name, declared):
    """Component-wise: 'app' covers 'app/x' but never 'application'. './src' and 'src//a' mean 'src' and 'src/a'."""
    import posixpath
    for path in declared:
        path = posixpath.normpath(path)
        if path != '.' and (name == path or name.startswith(path + '/')):
            return True
    return False


def path_digest(workspace, name):
    from .observations import observe_artifact
    from .publication import digest
    path = name.rstrip('/')
    try:
        # The target is the content git keeps for a link; it is read, never followed.
        return digest({'status': 'link', 'target': os.readlink(os.path.join(workspace, path))})
    except OSError:
        from .repository_paths import nested_head
        nested, head = nested_head(workspace, path)
        if nested:
            # Its changed files have names of their own, so the directory stands for its commit only.
            return digest({'status': 'repository', 'head': head})
        return digest(observe_artifact(workspace, path, listed=True))


def outermost_root(root, workspace):
    """A revision may live in the directory of the mission it revises, which is not work either."""
    root, workspace = Path(root).resolve(), Path(workspace).resolve()
    while root.parent != workspace and (root.parent / 'state/progress.json').is_file() and (root.parent / 'contract.json').is_file():
        root = root.parent
    return root


def mission_relative(root, workspace):
    if root is None:
        return None
    try:
        return str(outermost_root(root, workspace).relative_to(Path(workspace).resolve()))
    except ValueError:
        return None


def excluded(name, mission, workspace):
    """The mission root, and the empty lock that publishing a revision leaves beside it, are the controller's own files."""
    if mission and (name.rstrip('/') == mission or name.startswith(mission + '/')):
        return True
    if not PUBLICATION_LOCK.fullmatch(name.rsplit('/', 1)[-1]):
        return False
    import stat
    try:
        found = (Path(workspace) / name).lstat()
    except OSError:
        return False
    # Anything with content could be an input of the work.
    return stat.S_ISREG(found.st_mode) and not found.st_size


def bytecode(name):
    """What Python writes by itself when a module is imported."""
    return name.endswith('.pyc') and name.split('/')[-2:-1] == ['__pycache__']


def snapshot(workspace, root):
    """Dirty paths and HEAD now; any failure is reported as unavailable, never as clean."""
    from .repository_paths import changed_paths
    try:
        prefix, head = head_with(workspace, '--show-prefix')
        items = changed_paths(workspace, bytecode, prefix)
    except GitError as error:
        return {'status': 'unavailable', 'reason': str(error)}
    if len(items) > MAX_SCOPE_PATHS:
        return {'status': 'unavailable', 'reason': 'more than ' + str(MAX_SCOPE_PATHS) + ' changed paths'}
    mission = mission_relative(root, workspace)
    paths = {}
    for name in items:
        if not excluded(name, mission, workspace):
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
        if covered(name, declared) or excluded(name, mission, workspace):
            continue
        in_commit = name in extra
        if bytecode(name) and not in_commit and name not in end['paths']:
            continue  # a snapshot from an older release lists bytecode that nobody has to explain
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


def begin_step(contract, entry, state, root):
    """Take the snapshot later changes are compared with.

    Before 0.4.2.29 an interrupted attempt could leave just its snapshot, so what it changed is carried now. Other
    steps have worked since then, and their declared writes do not count."""
    if 'scope_start' in entry:
        carry(entry, state, root, sorted({name for step in contract['steps'] for name in step['effects']['writes']}))
    entry['scope_start'] = snapshot(state['workspace'], root)


def interrupt_attempt(step, entry, state, root):
    """Keep what an unfinished attempt changed outside its writes, because the next attempt takes a new snapshot."""
    if (entry.get('status') == 'in_progress' and 'scope_start' in entry
            and not (entry.get('revalidating') and 'discipline_outcome' in entry)):
        carry(entry, state, root, step['effects']['writes'])


def carry(entry, state, root, declared):
    start = entry.pop('scope_start')
    result = compare(start, snapshot(state['workspace'], root), declared, state['workspace'], root)
    names = None
    if result['status'] == 'performed':
        names = [item['path'] for item in result['observed']]
        if not names:
            return
        start = dict(start, paths={name: value for name, value in start['paths'].items() if name in names})
    entry.setdefault('scope_carried', []).append({'start': start, 'paths': names})


def put_back(names, entry, state, end, root):
    """Those of names that another step's interrupted attempt changed and that are again as that attempt found them."""
    restored = set()
    for other in state['steps'].values():
        items = other.get('scope_carried', []) if other is not entry else []
        if other is not entry and other.get('status') != 'in_progress' and 'scope_start' in other:
            # Left by a release before 0.4.2.29, which did not record what the attempt changed.
            items = [*items, {'start': other['scope_start'], 'paths': names}]
        for item in items:
            earlier = compare(item['start'], end, [], state['workspace'], root)
            if earlier['status'] == 'performed' and item['paths'] is not None:
                restored |= set(item['paths']) - {seen['path'] for seen in earlier['observed']}
    return restored


def observe_attempts(step, entry, state, root):
    """The active attempt, plus changes of interrupted attempts that are still there; None in paths means all."""
    declared, workspace = step['effects']['writes'], state['workspace']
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
    if result['observed']:
        restored = put_back([seen['path'] for seen in result['observed']], entry, state, end, root)
        result['observed'] = [seen for seen in result['observed'] if seen['path'] not in restored]
    result['observed'].sort(key=lambda seen: seen['path'])
    return result


def inherit_observations(parent_contract, parent, parent_root, state, root):
    """A revision started during an attempt keeps what that attempt changed outside its declared writes."""
    mission = mission_relative(root, state['workspace'])
    unobserved = dict(parent.get('scope_unobserved', {}))
    for step in parent_contract['steps']:
        entry = dict(parent.get('steps', {}).get(step['id'], {}))
        if 'scope_start' in entry and entry.get('status') not in ('in_progress', 'completed') and 'scope_carried' not in entry:
            # Left by a release before 0.4.2.29; other steps have worked since, so their writes do not count.
            carry(entry, {'workspace': state['workspace']}, parent_root,
                  sorted({name for other in parent_contract['steps'] for name in other['effects']['writes']}))
        active = entry.get('status') == 'in_progress' and 'scope_start' in entry
        result = entry.get('scope_check', {'status': 'performed'})
        if active or entry.get('scope_carried'):
            result = observe_attempts(step, entry, {'workspace': state['workspace'], 'steps': parent['steps']}, parent_root)
        if result['status'] != 'performed':
            # A revision must not turn work nobody could observe into work that was observed.
            unobserved[step['id']] = 'in the mission this one revises: ' + str(result.get('reason', 'not performed'))
        if not active and not entry.get('scope_carried'):
            continue
        # Publishing the revision left its own directory and a persistent lock file beside it.
        merge_observations(state, step['id'], [item for item in result['observed'] if not excluded(item['path'], mission, state['workspace'])])
    if unobserved:
        state['scope_unobserved'] = unobserved


def check_step(contract, state, step, entry, root):
    """Record what was seen before checks run; only a declared dedicated workspace can refuse."""
    result = observe_attempts(step, entry, state, root)
    names = [item['path'] for item in result['observed']]
    if names and contract.get('workspace_isolation') == 'dedicated':
        raise ValueError('undeclared changes observed in a workspace declared dedicated: ' + ', '.join(names)
                         + '. Nothing was reverted; inspect them, then correct them or publish a contract revision.')
    merge_observations(state, step['id'], result['observed'])
    entry['scope_check'] = result


def current_status(record, name, workspace):
    """A statement only applies to the content it described."""
    return record['status'] if path_digest(workspace, name) == record['digest'] else 'open'


def unanswered(record, name, workspace):
    """Open, and nobody has said anything about its present content; "unknown" is an answer too."""
    return current_status(record, name, workspace) == 'open' and (
        not record['notes'] or record['notes'][-1]['digest'] != path_digest(workspace, name))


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
    records = state.get('scope_observations', {})
    # A directory stands for the paths below it without a statement; a statement already made, also "unknown", keeps its words.
    below = sorted(name for name in records if args.path and (args.path == '.' or covered(name, [args.path])))
    names = [args.path] if args.path in records else [name for name in below if unanswered(records[name], name, state['workspace'])]
    if below and not names:
        from .discipline import first_names
        raise ValueError('every observed path below ' + args.path + ' already has a statement; to change one, name its exact path: '
                         + first_names(below))
    if not names:
        raise ValueError('scope-note applies only to an observed path; see the scope report')
    rationale = args.rationale if nonblank(args.rationale) else args.reason
    if args.disposition not in DISPOSITIONS or not nonblank(rationale):
        raise ValueError('scope-note requires --disposition mine|not_mine|unknown and a nonblank --rationale (--reason is accepted too)')
    for name in names:
        current = path_digest(state['workspace'], name)
        records[name]['notes'].append({'disposition': args.disposition, 'rationale': rationale, 'digest': current,
                                       'timestamp': now(), 'kind': 'recorded statement, not proof'})
        records[name].update(status=DISPOSITIONS[args.disposition], digest=current)


def validate_scope_state(state):
    if not isinstance(state.get('scope_unobserved', {}), dict):
        raise ValueError('invalid scope observations')
    groups = [state.get(key, {}) for key in ('scope_observations', 'scope_declared')]
    if not all(isinstance(records, dict) for records in groups):
        raise ValueError('invalid scope observations')
    for record in [record for records in groups for record in records.values()]:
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
