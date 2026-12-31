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


class ControllerChanged(ValueError):
    """The installed version or engine differs from the acknowledged controller."""


def executable(root, name, identities):
    """Popen can continue searching PATH after a missing script interpreter.

    identities belongs to one observation: it keeps each name's search result and each resolved file's identity,
    because PATH can hold many slow directories, such as the Windows ones under WSL."""
    if name in identities:
        return identities[name]
    paths = [Path(root) / name] if '/' in name else [Path(root) / item / name for item in os.get_exec_path()]
    candidates = list(dict.fromkeys(path for path in paths if os.access(path, os.X_OK) and not path.is_dir()))
    if len(candidates) > 32:
        raise ValueError('too many executable candidates for validation: ' + name)
    results = []
    for path in candidates:
        target = path.resolve(strict=True)
        if target not in identities:
            identities[target] = executable_identity(target)
        results.append(identities[target])
    identities[name] = results[0] if len(results) == 1 else results or None
    return identities[name]


def executable_identity(path, *, include_interpreter=True):
    target = Path(path).resolve(strict=True)
    fd = os.open(target, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_TOOL_BYTES:
            raise ValueError('validation executable is not a bounded regular file')
        identity = hashlib.sha256()
        size = 0
        interpreter = None
        while chunk := stream.read(65536):
            if not size and include_interpreter and chunk.startswith(b'#!'):
                words = chunk[2:256].split(b'\n', 1)[0].split()
                if words and words[0].startswith(b'/') and b'\0' not in words[0]:
                    interpreter = Path(os.fsdecode(words[0]))
            size += len(chunk)
            if size > before.st_size:
                raise ValueError('validation executable grew during observation')
            identity.update(chunk)
        after = os.fstat(fd)
        if (size != before.st_size or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError('validation executable changed during observation')
    result = [str(target), identity.hexdigest(), stat.S_IMODE(before.st_mode)]
    if interpreter is not None:
        available = os.access(interpreter, os.X_OK) and not interpreter.is_dir()
        result.append(executable_identity(interpreter, include_interpreter=False) if available else None)
    return result


def toolchain(root, step, identities=None):
    names = set(step['validation'].get('tools', []))
    names.add(sys.executable)
    for check in step['verify']:
        if isinstance(check, list):
            if check[0] == 'exit0':
                names.add(check[1])
            elif check[0] in PROGRAMS:
                names.add(PROGRAMS[check[0]])
    # Preserve every search candidate and its order, but search each name and read each resolved executable once per observation.
    identities = {} if identities is None else identities
    tools = {name: executable(root, name, identities) for name in sorted(names)}
    for name in step['validation'].get('tools', []):
        if tools[name] is None:
            raise ValueError('declared validation tool unavailable: ' + name)
    return digest(tools)


def observation(state):
    from .workspace_identity import Observation
    return Observation(state['workspace'], state.get('validation_mission'))


def snapshot(step, state, observed=None):
    """Bind one step to a fresh reading, or to the reading a coverage report shares between its steps."""
    from .approvals import validate_approval_workspace
    from .controller_identity import current_identity
    from .workspace_identity import measure
    validate_approval_workspace(state)
    observed = observed or observation(state)
    root = state['workspace']
    controller = current_identity()
    from .fsio import read_bounded
    version = read_bounded(Path(__file__).resolve().parents[2] / 'VERSION', 128)[0].decode('utf-8').strip()
    if controller != state.get('controller') or version != controller['version']:
        raise ControllerChanged('controller identity changed; adopt the installed controller before revalidation')
    env = set(DEFAULT_ENV) | set(step['validation'].get('env', []))
    environment = digest([sys.version, sys.platform, os.uname().machine, {name: os.environ.get(name) for name in sorted(env)}])
    return dict(measure(observed, step), workspace=root, controller=controller,
                environment=environment, toolchain=toolchain(root, step, observed.executables), checks=digest(step),
                contract_hash=state['contract_hash'])


def receipt(binding, tier, evidence):
    return dict(binding, tier=tier, evidence=digest(evidence))


def difference(expected, actual):
    """Report only fixed identity dimensions, never their values."""
    fields = sorted(name for name, value in actual.items() if expected.get(name) != value)
    return {'reason': 'changed', 'fields': fields} if fields else None


def issue(step, state, entry, observed=None):
    """Allow a post-commit HEAD change only when the committed tree matches."""
    recorded = entry.get('validation_receipt')
    if not isinstance(recorded, dict) or recorded.get('tier') != 'full':
        return {'reason': 'missing_full_receipt', 'fields': []}
    evidence = entry.get('evidence', [])
    if (len(evidence) != len(step['verify']) or any(e.get('code') != 0 for e in evidence)
            or {e.get('check') for e in evidence} != set(range(len(step['verify'])))):
        return {'reason': 'incomplete_evidence', 'fields': []}
    try:
        observed = observed or observation(state)
        binding = snapshot(step, state, observed)
        if recorded.get('head') != binding['head'] and binding['head']:
            if observed.committed_tree(binding['head']) == binding['tree']:
                binding['head'] = recorded.get('head')
        expected = receipt(binding, 'full', evidence)
        if recorded == expected:
            return None
        return difference(recorded, expected) or {'reason': 'invalid_receipt', 'fields': []}
    except ControllerChanged:
        return {'reason': 'changed', 'fields': ['controller']}
    except (OSError, ValueError, RuntimeError):
        return {'reason': 'unavailable', 'fields': []}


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
