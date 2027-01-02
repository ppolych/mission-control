"""Which paths git shows as changed, also inside a submodule or a repository that lies in the workspace."""
import os

from .git_read import GitError, head_with, null_separated, run_git
from .settings import MAX_TREE_DEPTH


def nested_head(workspace, name):
    """(True, HEAD) when the directory is the top of its own repository, else (False, None); a link is not followed."""
    path = os.path.join(os.path.realpath(workspace), name.rstrip('/'))
    if not os.path.lexists(os.path.join(path, '.git')) or os.path.realpath(path) != path:
        return False, None
    try:
        prefix, head = head_with(path, '--show-prefix')
    except GitError:
        return False, None
    return not prefix, head


def rows(workspace):
    """(name, changed itself, changed inside) for each entry of git status; the last two differ only for a submodule."""
    listed = null_separated(run_git(workspace, 'status', '--porcelain=v2', '-z', '--untracked-files=all',
                                    '--no-renames', '--ignore-submodules=none', '--', '.'))
    for item in listed:
        kind = item[0]
        if kind == '?':
            yield item[2:], True, item.endswith('/'), True
        elif kind in '1u':
            fields = item.split(' ', 8 if kind == '1' else 10)
            state, submodule = fields[1], fields[2]
            within = submodule[0] == 'S' and submodule[2:] != '..'
            yield fields[-1], not within or state[0] != '.' or submodule[1] == 'C', within, False


def changed_paths(workspace, ignored, prefix='', depth=0):
    """Changed names below the workspace. Files in a nested repository are named one by one, so that a declared write there
    is told apart from its neighbors."""
    found = []
    for name, itself, within, untracked in rows(workspace):
        name = name[len(prefix):] if name.startswith(prefix) else name
        if untracked and ignored(name):
            continue
        within = within and depth < MAX_TREE_DEPTH and nested_head(workspace, name)[0]
        inner = changed_paths(os.path.join(workspace, name), ignored, '', depth + 1) if within else []
        found += ([name] if itself or not within else []) + [name.rstrip('/') + '/' + item for item in inner]
    return found
