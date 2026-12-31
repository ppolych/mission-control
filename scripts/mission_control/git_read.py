"""Read-only git calls with a scrubbed environment; never used to change a repository."""
import os

GIT_TIMEOUT_SECONDS = 30


class GitError(ValueError):
    """Git could not answer; callers must not treat this as a clean result."""


def run_git(workspace, *args, ok=(0,), literal=True, given=None):
    # core.fsmonitor can name a command to run from repository configuration.
    command = ['git', '-C', str(workspace), *(['--literal-pathspecs'] if literal else []), '-c', 'core.fsmonitor=false',
               # A relative diff would name paths from the workspace and leave out the rest of the repository.
               '-c', 'diff.relative=false',
               '-c', 'status.submoduleSummary=false', *args]
    result = _run(command, filter_overrides(workspace), given)
    if result.returncode not in ok:
        raise GitError('git ' + args[0] + ' failed: ' + os.fsdecode(result.stderr).strip()[:200])
    return result


def _run(command, overrides=(), given=None):
    import subprocess
    # A hook sets GIT_DIR and similar variables that would redirect these reads.
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    environment['GIT_OPTIONAL_LOCKS'] = '0'
    # A replacement ref must never substitute another commit, tree or blob for the object being certified.
    environment['GIT_NO_REPLACE_OBJECTS'] = '1'
    # GIT_CONFIG_KEY_n takes any key, so a driver name containing '=' cannot escape the override as it could with -c.
    for index, (key, value) in enumerate(overrides):
        environment['GIT_CONFIG_KEY_' + str(index)] = key
        environment['GIT_CONFIG_VALUE_' + str(index)] = value
    if overrides:
        environment['GIT_CONFIG_COUNT'] = str(len(overrides))
    try:
        source = {'stdin': subprocess.DEVNULL} if given is None else {'input': given}
        return subprocess.run(command, capture_output=True, env=environment, timeout=GIT_TIMEOUT_SECONDS, **source)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitError('git could not run: ' + type(error).__name__) from error


_SETTINGS = {}


def filter_overrides(workspace):
    return _settings(workspace)[0]


def ignores_file_mode(workspace):
    """core.fileMode=false: the file system shows no usable executable bit, so git keeps the one in its index."""
    return _settings(workspace)[1]


def _settings(workspace):
    """Empty every filter driver the configuration names, so comparing work-tree files never runs a clean filter.

    git diff against the work tree and git status run filter.<driver>.clean on a file whose stat changed. Reading
    the configuration runs nothing; the result is kept for this process only, one command."""
    key = str(workspace)
    if key not in _SETTINGS:
        listed = _run(['git', '-C', key, 'config', '-z', '--get-regexp', r'^(filter\.|core\.filemode$)'])
        names = set()
        ignores_mode = False
        for item in listed.stdout.split(b'\0') if listed.returncode == 0 else ():
            name, _, value = os.fsdecode(item).partition('\n')
            if name == 'core.filemode':
                ignores_mode = value.lower() in ('false', 'no', 'off', '0')
            elif name.count('.') >= 2:
                names.add(name[len('filter.'):name.rindex('.')])
        overrides = tuple((option, value) for name in sorted(names)
                          for option, value in (('filter.' + name + '.clean', ''), ('filter.' + name + '.process', ''),
                                                ('filter.' + name + '.required', 'false')))
        _SETTINGS[key] = overrides, ignores_mode
    return _SETTINGS[key]


def text(result):
    return os.fsdecode(result.stdout).strip()


def null_separated(result):
    return [os.fsdecode(item) for item in result.stdout.split(b'\0') if item]


def repository_prefix(workspace):
    """Path of the workspace inside its repository, ending in / unless it is the top."""
    return os.fsdecode(run_git(workspace, 'rev-parse', '--show-prefix').stdout).removesuffix('\n')


def blobs(workspace, identities):
    """Yield (object ID, raw content) for blobs of one repository, read by one git process."""
    data = run_git(workspace, 'cat-file', '--batch', given=''.join(name + '\n' for name in identities).encode()).stdout
    position = 0
    for name in identities:
        end = data.find(b'\n', position)
        header = data[position:max(end, position)].split()
        if len(header) != 3 or header[0] != name.encode() or header[1] != b'blob':
            raise GitError('git cat-file did not return the blob ' + name)
        position = end + 1 + int(header[2])
        if data[position:position + 1] != b'\n':
            raise GitError('git cat-file returned an incomplete blob ' + name)
        yield name, data[end + 1:position]
        position += 1


def head_with(workspace, option):
    """One rev-parse answer and the HEAD commit, or None before the first commit, from one process."""
    result = run_git(workspace, 'rev-parse', option, '-q', '--verify', 'HEAD', ok=(0, 1))
    lines = os.fsdecode(result.stdout).removesuffix('\n').split('\n')
    head = lines.pop() if result.returncode == 0 else None
    return '\n'.join(lines), head
