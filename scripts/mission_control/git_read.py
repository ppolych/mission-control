"""Read-only git calls with a scrubbed environment; never used to change a repository."""
import os

GIT_TIMEOUT_SECONDS = 30


class GitError(ValueError):
    """Git could not answer; callers must not treat this as a clean result."""


def run_git(workspace, *args, ok=(0,), literal=True):
    # core.fsmonitor can name a command to run from repository configuration.
    command = ['git', '-C', str(workspace), *(['--literal-pathspecs'] if literal else []), '-c', 'core.fsmonitor=false',
               '-c', 'status.submoduleSummary=false', *args]
    result = _run(command, filter_overrides(workspace))
    if result.returncode not in ok:
        raise GitError('git ' + args[0] + ' failed: ' + os.fsdecode(result.stderr).strip()[:200])
    return result


def _run(command, overrides=()):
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
        return subprocess.run(command, capture_output=True, env=environment, stdin=subprocess.DEVNULL, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitError('git could not run: ' + type(error).__name__) from error


_FILTERS = {}


def filter_overrides(workspace):
    """Empty every filter driver the configuration names, so comparing work-tree files never runs a clean filter.

    git diff against the work tree and git status run filter.<driver>.clean on a file whose stat changed. Reading
    the configuration runs nothing; the result is kept for this process only, one command."""
    key = str(workspace)
    if key not in _FILTERS:
        listed = _run(['git', '-C', key, 'config', '-z', '--get-regexp', r'^filter\.'])
        names = set()
        for item in listed.stdout.split(b'\0') if listed.returncode == 0 else ():
            name = os.fsdecode(item.split(b'\n', 1)[0])
            if name.count('.') >= 2:
                names.add(name[len('filter.'):name.rindex('.')])
        _FILTERS[key] = tuple((option, value) for name in sorted(names)
                              for option, value in (('filter.' + name + '.clean', ''), ('filter.' + name + '.process', ''),
                                                    ('filter.' + name + '.required', 'false')))
    return _FILTERS[key]


def text(result):
    return os.fsdecode(result.stdout).strip()


def null_separated(result):
    return [os.fsdecode(item) for item in result.stdout.split(b'\0') if item]


def repository_prefix(workspace):
    """Path of the workspace inside its repository, ending in / unless it is the top."""
    return text(run_git(workspace, 'rev-parse', '--show-prefix'))
