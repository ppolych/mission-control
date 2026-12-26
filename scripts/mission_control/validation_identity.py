"""Fresh validation bindings. Only digests and bounded identity metadata enter receipts."""
import hashlib
import os
from pathlib import Path
import stat
import sys

from .publication import digest

DEFAULT_ENV = ('PATH', 'LANG', 'LC_ALL', 'LC_CTYPE', 'PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'GOFLAGS',
               'GOTOOLCHAIN', 'RUSTFLAGS', 'CARGO_HOME', 'NODE_OPTIONS', 'VERIFY_TIMEOUT')
PROGRAMS = {'exec': 'bash', 'test': 'test', 'grep': 'grep', 'not_grep': 'grep'}
MAX_TOOL_BYTES = 256 * 1024 * 1024


def executable(root, name):
    """Fingerprint the selected executable without running a version probe."""
    import shutil
    search = os.pathsep.join(str(Path(root) / item) for item in os.get_exec_path())
    path = shutil.which(name, path=search) if '/' not in name else str(Path(root) / name)
    if not path or not os.access(path, os.X_OK):
        return None
    target = Path(path).resolve(strict=True)
    fd = os.open(target, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_TOOL_BYTES:
            raise ValueError('validation executable is not a bounded regular file')
        identity = hashlib.sha256()
        size = 0
        while chunk := stream.read(65536):
            size += len(chunk)
            if size > before.st_size:
                raise ValueError('validation executable grew during observation')
            identity.update(chunk)
        after = os.fstat(fd)
        if (size != before.st_size or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError('validation executable changed during observation')
    return [str(target), identity.hexdigest(), stat.S_IMODE(before.st_mode)]


def toolchain(root, step):
    names = set(step['validation'].get('tools', []))
    names.add(sys.executable)
    for check in step['verify']:
        if isinstance(check, list):
            if check[0] == 'exit0':
                names.add(check[1])
            elif check[0] in PROGRAMS:
                names.add(PROGRAMS[check[0]])
    tools = {name: executable(root, name) for name in sorted(names)}
    for name in step['validation'].get('tools', []):
        if tools[name] is None:
            raise ValueError('declared validation tool unavailable: ' + name)
    return digest(tools)


def snapshot(step, state):
    from .approvals import validate_approval_workspace
    from .controller_identity import current_identity
    from .workspace_identity import measure
    validate_approval_workspace(state)
    root = state['workspace']
    controller = current_identity()
    from .fsio import read_bounded
    version = read_bounded(Path(__file__).resolve().parents[2] / 'VERSION', 128)[0].decode('utf-8').strip()
    if controller != state.get('controller') or version != controller['version']:
        raise ValueError('controller identity changed; adopt the installed controller before revalidation')
    env = set(DEFAULT_ENV) | set(step['validation'].get('env', []))
    environment = digest([sys.version, sys.platform, os.uname().machine, {name: os.environ.get(name) for name in sorted(env)}])
    return dict(measure(root, state.get('validation_mission'), step), workspace=root, controller=controller,
                environment=environment, toolchain=toolchain(root, step), checks=digest(step),
                contract_hash=state['contract_hash'])


def receipt(binding, tier, evidence):
    return dict(binding, tier=tier, evidence=digest(evidence))


def current(step, state, entry):
    """Before a commit the HEAD may be the base. Afterwards only the same content can qualify."""
    recorded = entry.get('validation_receipt')
    if not recorded or recorded.get('tier') != 'full':
        return False
    evidence = entry.get('evidence', [])
    if (len(evidence) != len(step['verify']) or any(e.get('code') != 0 for e in evidence)
            or {e.get('check') for e in evidence} != set(range(len(step['verify'])))):
        return False
    try:
        binding = snapshot(step, state)
        if recorded.get('head') != binding['head']:
            from .git_read import repository_prefix
            from .workspace_identity import commit_tree
            if not binding['head'] or commit_tree(state['workspace'], binding['head'], repository_prefix(state['workspace'])) != binding['tree']:
                return False
            binding['head'] = recorded.get('head')
        return recorded == receipt(binding, 'full', evidence)
    except (OSError, ValueError, RuntimeError):
        return False


def reusable(step, entry, binding, index):
    if index not in step['validation'].get('reuse', []):
        return None
    prior = entry.get('fast_validation', {})
    evidence = prior.get('evidence', [])
    if prior.get('receipt') != receipt(binding, 'fast', evidence):
        return None
    for result in evidence:
        if result.get('check') == index and result.get('code') == 0 and result.get('identity') == step['verify'][index]:
            return dict(result, reused=True)
    return None
