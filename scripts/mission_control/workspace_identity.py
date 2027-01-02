"""Bounded byte observations for exact validation and the corresponding Git tree."""
import hashlib
import os
from pathlib import Path
import stat

from .fsio import below_a_file, open_directory_chain
from .observations import DERIVED
from .publication import digest
from .scope_check import excluded
from .settings import MAX_TREE_DEPTH, MAX_TREE_ENTRIES

MAX_FILE = 16 * 1024 * 1024
MAX_BYTES = 128 * 1024 * 1024


def git_context(workspace):
    from .git_read import head_with
    root = Path(workspace)
    if not any(os.path.lexists(parent / '.git') for parent in (root, *root.parents)):
        return None, None
    fmt, head = head_with(root, '--show-object-format')
    if fmt not in ('sha1', 'sha256'):
        raise ValueError('unsupported Git object format')
    return fmt, head


def derived(name):
    """Bytecode a test run leaves behind outside the index is no input: it would make the first run look like a change."""
    return any(part in DERIVED for part in name.split('/'))


def files_without_git(root, mission):
    """Walk with directory descriptors so a replaced parent cannot redirect the traversal."""
    paths = []
    count = 0

    def visit(fd, prefix, depth):
        nonlocal count
        if depth > MAX_TREE_DEPTH:
            raise ValueError('validation workspace too deep')
        with os.scandir(fd) as entries:
            for item in entries:
                count += 1
                if count > MAX_TREE_ENTRIES:
                    raise ValueError('too many validation paths')
                name = prefix + item.name
                if excluded(name, mission, root) or derived(name):
                    continue
                if item.is_dir(follow_symlinks=False):
                    child = open_directory_chain(root, Path(name).parts)
                    try:
                        visit(child, name + '/', depth + 1)
                    finally:
                        os.close(child)
                else:
                    paths.append(name)

    directory = open_directory_chain(root, ())
    try:
        visit(directory, '', 0)
    finally:
        os.close(directory)
    return paths


def workspace_files(root, mission, fmt, left_out=None):
    if not fmt:
        return files_without_git(root, mission)
    from .git_read import null_separated, run_git
    # With -t each name follows a tag, which is ? for a file outside the index and S for one that a sparse checkout leaves out.
    listed = null_separated(run_git(root, 'ls-files', '-z', '-t', '--cached', '--others', '--exclude-standard', '--', '.'))
    names = [row[2:] for row in listed if row[0] != '?' or not derived(row[2:])]
    if len(names) > MAX_TREE_ENTRIES or len(names) != len(set(names)):
        raise ValueError('validation needs a bounded, unambiguous Git index')
    if left_out is not None:
        left_out.update(row[2:] for row in listed if row[0] == 'S')
    return [name for name in names if not excluded(name, mission, root)]


def file_identity(root, name, fmt, remaining):
    """Return mode and byte hashes. Git hashes the raw blob, without invoking filters."""
    parts = Path(name).parts
    directory = fd = None
    try:
        directory = open_directory_chain(root, parts[:-1])
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > min(MAX_FILE, remaining):
            raise ValueError('validation requires bounded regular files: ' + name)
        content = hashlib.sha256()
        blob = hashlib.new(fmt) if fmt else None
        if blob:
            blob.update(b'blob ' + str(before.st_size).encode() + b'\0')
        size = 0
        while chunk := os.read(fd, 65536):
            size += len(chunk)
            if size > before.st_size:
                raise ValueError('file grew during validation: ' + name)
            content.update(chunk)
            if blob:
                blob.update(chunk)
        after = os.fstat(fd)
        if (size != before.st_size or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError('file changed during validation: ' + name)
        mode = '100755' if before.st_mode & stat.S_IXUSR else '100644'
        return [mode, blob.hexdigest() if blob else content.hexdigest()], [stat.S_IMODE(before.st_mode), content.hexdigest()], size
    except FileNotFoundError:
        return None, None, 0
    except OSError as error:
        if isinstance(error, NotADirectoryError) and below_a_file(root, parts):
            return None, None, 0
        raise ValueError('unobservable validation path: ' + name) from error
    finally:
        if fd is not None:
            os.close(fd)
        if directory is not None:
            os.close(directory)


def declared_paths(step):
    paths = set(step['effects']['writes'] + step['effects']['reads'] + step.get('watch', []))
    for check in step['verify']:
        if isinstance(check, list) and check[0] in ('file', 'not_file', 'grep', 'not_grep'):
            paths.add(check[-1])
    return paths


class Observation:
    """One reading of the workspace, its tools and its commit, for a single binding or a single coverage report.

    Never keep one across commands or across a check: a new Observation is the only way to see a later change."""

    def __init__(self, workspace, mission):
        self.workspace = workspace
        self.mission = mission
        self.executables = {}
        self._listing = None
        self._files = {}
        self._committed = None
        self._index = None
        self._left_out = set()

    def listing(self):
        if self._listing is None:
            fmt, head = git_context(self.workspace)
            self._listing = fmt, head, frozenset(workspace_files(self.workspace, self.mission, fmt, self._left_out))
        return self._listing

    def file(self, name, fmt, remaining):
        """Read a file once; the byte limit still applies to each step that includes it."""
        if name not in self._files:
            self._files[name] = file_identity(self.workspace, name, fmt, remaining)
        if self._files[name][2] > remaining:
            raise ValueError('validation requires bounded regular files: ' + name)
        return self._files[name]

    def read_together(self, names, fmt):
        """On a slow file system read the files not seen yet in parallel, each exactly as file() reads it.

        A file that cannot be read, or that comes after the byte limit, is left to file(), which names the problem."""
        from .loader import WORKERS, on_slow_filesystem, read_all
        missing = [name for name in names if name not in self._files]
        if len(missing) < 2 or not on_slow_filesystem(self.workspace):
            return
        sizes = []

        def read(name):
            if sum(sizes) > MAX_BYTES:
                return None
            try:
                found = file_identity(self.workspace, name, fmt, MAX_FILE)
            except (OSError, ValueError):
                return None
            sizes.append(found[2])
            return found
        found = zip(missing, read_all(missing, read, min(WORKERS, len(missing))))
        self._files.update((name, value) for name, value in found if value is not None)

    def mode(self, name, seen):
        """The mode git would commit: its index decides when core.fileMode is false."""
        from .git_read import ignores_file_mode
        if not self.listing()[0] or not ignores_file_mode(self.workspace):
            return seen
        return self.index().get(name, ['100644'])[0]

    def index(self):
        from .git_read import null_separated, run_git
        if self._index is None:
            rows = null_separated(run_git(self.workspace, 'ls-files', '-s', '-z', '--', '.'))
            self._index = {name: meta.split(' ')[:2] for meta, _, name in (row.partition('\t') for row in rows)}
        return self._index

    def sparse(self, name):
        """Mode and object ID of a file that a sparse checkout leaves out on purpose; git commits it unchanged."""
        return self.index().get(name) if name in self._left_out else None

    def committed_tree(self, head):
        if self._committed is None:
            from .git_read import repository_prefix
            self._committed = commit_tree(self.workspace, head, repository_prefix(self.workspace))
        return self._committed


def measure(observed, step):
    from .contract import relative_path
    fmt, head, paths = observed.listing()
    mission = observed.mission
    declared = declared_paths(step)
    for name in declared:
        relative_path(name)
    tree, content = {}, {}
    remaining = MAX_BYTES
    observed.read_together(sorted(name for name in paths | declared if not excluded(name, mission, observed.workspace)), fmt)
    for name in sorted(paths | declared):
        if excluded(name, mission, observed.workspace):
            raise ValueError('validation input inside the mission directory')
        blob, raw, size = observed.file(name, fmt, remaining)
        remaining -= size
        if name in paths and blob:
            tree[name] = [observed.mode(name, blob[0]), blob[1]]
        elif name in paths and observed.sparse(name):
            tree[name] = observed.sparse(name)
        if raw or name in declared:
            content[name] = raw
    return {'head': head, 'tree': digest(tree), 'content': digest(content), 'format': fmt,
            'external_inputs': sorted(name for name in declared - paths if content[name] is not None)}


def commit_tree(workspace, commit, prefix):
    """Hash the exact target subtree, including tracked inputs unrelated to declared writes."""
    from .git_read import null_separated, run_git
    args = [prefix.rstrip('/')] if prefix else []
    rows = null_separated(run_git(workspace, 'ls-tree', '-r', '-z', '--full-tree', commit, '--', *args))
    if len(rows) > MAX_TREE_ENTRIES:
        raise ValueError('commit tree exceeds validation limit')
    tree = {}
    for row in rows:
        meta, name = row.split('\t', 1)
        mode, _, oid = meta.split(' ')
        if not name.startswith(prefix):
            raise ValueError('unexpected commit path outside the workspace')
        tree[name[len(prefix):]] = [mode, oid]
    return digest(tree)
