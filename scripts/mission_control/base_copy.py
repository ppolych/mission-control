"""The temporary copies prove runs in: made without following links, bounded, and changed only inside themselves.

Every write and removal stays inside a copy: no link in a copy is ever written through. Content is put back from
the mission base only when git would check it out byte for byte; a path a checkout would convert (eol, filters,
ident, encoding) or one inside a submodule is refused, since its raw blob is not what the tests would have seen.
"""
import os
import posixpath
import stat
from pathlib import Path

MAX_COPY_FILES = 100_000
MAX_COPY_BYTES = 1 << 30
ATTRIBUTE_BATCH = 200
# Derived bytecode keyed by source mtime and size: one copied beside a put-back source written in the same second
# would load the current implementation instead of the base one.
DERIVED = ('__pycache__',)


class Unavailable(Exception):
    """The copy could not be made or run, so the proof is inconclusive."""


class Budget:
    def __init__(self):
        self.files = self.size = 0

    def add(self, size):
        self.files += 1
        self.size += size
        if self.files > MAX_COPY_FILES or self.size > MAX_COPY_BYTES:
            raise Unavailable('the repository has more than ' + str(MAX_COPY_FILES) + ' files or '
                              + str(MAX_COPY_BYTES >> 20) + ' MB to copy')


def remove(path):
    """Remove a file, link or directory tree, making read-only directories writable first."""
    if not os.path.lexists(path):
        return
    if path.is_symlink() or not path.is_dir():
        path.unlink()
        return
    def writable(directory):
        # Before listing it, so a directory a test made unreadable is still removed.
        os.chmod(directory, 0o700)
        with os.scandir(directory) as entries:
            children = [Path(entry.path) for entry in entries if entry.is_dir(follow_symlinks=False)]
        for child in children:
            writable(child)
    writable(path)
    import shutil
    shutil.rmtree(path)


def copy_entry(source, target, budget):
    """Copy one file, link or directory without following links; returns False when nothing is there."""
    import shutil
    try:
        info = os.lstat(source)
    except (FileNotFoundError, NotADirectoryError):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    if stat.S_ISLNK(info.st_mode):
        budget.add(0)
        os.symlink(os.readlink(source), target)
    elif stat.S_ISREG(info.st_mode):
        budget.add(info.st_size)
        shutil.copyfile(source, target, follow_symlinks=False)
        os.chmod(target, stat.S_IMODE(info.st_mode) | stat.S_IWUSR)
    elif stat.S_ISDIR(info.st_mode):
        # A submodule's work tree, or a directory a step declares as one write.
        target.mkdir(exist_ok=True)
        for name in sorted(os.listdir(source)):
            if name != '.git' and name not in DERIVED:
                copy_entry(source / name, target / name, budget)
    return True


class RealParents:
    """Accept a path only when no directory above it is a link, so a copy never reads through one."""
    def __init__(self, top):
        self.top = top
        self.known = {'': True}

    def __call__(self, name):
        parent = posixpath.dirname(name)
        if parent not in self.known:
            above = self(parent)
            self.known[parent] = above and not (self.top / parent).is_symlink() and (self.top / parent).is_dir()
        return self.known[parent]


def inside(name):
    normal = posixpath.normpath(name)
    return not (normal.startswith('/') or normal == '..' or normal.startswith('../')), normal


def parents(name):
    while name := posixpath.dirname(name):
        yield name


def copy_repository(top, destination, skip, budget):
    from .git_read import null_separated, run_git
    names = sorted(set(null_separated(run_git(top, 'ls-files', '-z', '--cached', '--others', '--exclude-standard'))))
    real_parents = RealParents(top)
    replaced = {parent for name in names for parent in parents(name)}
    for name in names:
        if skip and (name == skip or name.startswith(skip + '/')):
            continue
        if any(part in DERIVED for part in name.split('/')):
            continue
        # A tracked file that is a directory now is copied through the files listed in it.
        if name in replaced and not (top / name).is_symlink() and (top / name).is_dir():
            continue
        if real_parents(name):
            copy_entry(top / name, destination / name, budget)


def make_copy(top, destination, skip):
    """A new copy of the repository's current files at destination, which must not exist yet."""
    from .git_read import GitError
    budget = Budget()
    try:
        destination.mkdir()
        copy_repository(top, destination, skip, budget)
    except (GitError, OSError) as error:
        raise Unavailable('the copy failed: ' + str(error)) from error
    return budget


def tree_items(top, commit, name, recursive):
    """(mode, kind, object, path) under name at commit, or name's own entry when not recursive."""
    from .git_read import run_git
    output = run_git(top, 'ls-tree', *(['-r'] if recursive else []), '-z', '--full-tree', commit, '--', name).stdout
    items = []
    for item in output.split(b'\0'):
        if item:
            meta, path = item.split(b'\t', 1)
            items.append((*meta.decode().split(), os.fsdecode(path)))
    return items


def base_entries(top, commit, name):
    """(mode, object, path) for each blob under name at commit; empty when name did not exist there.

    A submodule at or above name has no blob content to put back, so it is refused, never read as absent."""
    parts = name.split('/')
    for depth in range(1, len(parts)):
        if any(kind == 'commit' for _, kind, _, _ in tree_items(top, commit, '/'.join(parts[:depth]), False)):
            raise Unavailable('a declared path is inside a submodule at the mission base: ' + name)
    entries = []
    for mode, kind, obj, path in tree_items(top, commit, name, True):
        if kind == 'commit':
            raise Unavailable('a declared path is or holds a submodule at the mission base: ' + name)
        if kind == 'blob':
            entries.append((mode, obj, path))
    return entries


def refuse_conversions(top, paths):
    """Refuse paths whose checkout git would convert, since a raw blob then differs from what the tests saw."""
    from .git_read import run_git, text
    if not paths:
        return
    crlf = (text(run_git(top, 'config', '--get', 'core.autocrlf', ok=(0, 1))).lower() == 'true'
            or text(run_git(top, 'config', '--get', 'core.eol', ok=(0, 1))).lower() == 'crlf')
    for start in range(0, len(paths), ATTRIBUTE_BATCH):
        fields = run_git(top, 'check-attr', '-z', 'text', 'eol', 'filter', 'ident', 'working-tree-encoding', '--',
                         *paths[start:start + ATTRIBUTE_BATCH]).stdout.split(b'\0')
        values = {}
        for index in range(0, len(fields) - 2, 3):
            values.setdefault(os.fsdecode(fields[index]), {})[fields[index + 1].decode()] = fields[index + 2].decode()
        for path, attributes in values.items():
            unset = ('unspecified', 'unset')
            # With core.autocrlf or core.eol=crlf, any file not marked -text may be converted to CRLF on checkout.
            if (attributes.get('filter') not in unset or attributes.get('ident') == 'set'
                    or attributes.get('working-tree-encoding') not in unset or attributes.get('eol') == 'crlf'
                    or (crlf and attributes.get('text') != 'unset')):
                raise Unavailable('git converts ' + path + ' on checkout (eol, filter, ident or encoding), so its content '
                                  'at the mission base cannot be put back byte for byte')


def writable_target(copy, name):
    """copy / name, refused when the copy itself or a directory above name in it is a link."""
    if copy.is_symlink() or copy.parent.is_symlink():
        raise Unavailable('the temporary copy was replaced by a link')
    current = copy
    for part in Path(name).parts[:-1]:
        current = current / part
        if current.is_symlink():
            raise Unavailable('a declared path passes through a link in the repository: ' + name)
    return copy / name


def put_back(top, copy, base, names, budget):
    """Replace each name in the copy with its content at the mission base, or remove it when it did not exist."""
    from .git_read import run_git
    planned = [(name, base_entries(top, base['commit'], name) if base.get('status') == 'commit' else []) for name in names]
    refuse_conversions(top, [path for _, entries in planned for _, _, path in entries])
    for name, entries in planned:
        remove(writable_target(copy, name))
        for mode, obj, path in entries:
            data = run_git(top, 'cat-file', 'blob', obj).stdout
            budget.add(len(data))
            destination = writable_target(copy, path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if mode == '120000':
                os.symlink(os.fsdecode(data), destination)
            else:
                destination.write_bytes(data)
                os.chmod(destination, 0o755 if mode == '100755' else 0o644)


def keep_tests_current(top, copy, names, budget):
    """Put each test path back as it is in the workspace now, after put_back may have replaced a directory holding it."""
    for name in names:
        target = writable_target(copy, name)
        remove(target)
        copy_entry(top / name, target, budget)
