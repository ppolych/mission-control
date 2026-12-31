"""Load the package from one parallel reading when it is installed on a slow file system.

Under WSL every file operation on a Windows drive takes about a millisecond, and importing modules one
at a time needs hundreds of them. Nothing is kept between commands. The controller identity reads every
file again whenever it is asked for, so a changed module is noticed exactly as with ordinary imports.
"""
from importlib.machinery import ModuleSpec, SourceFileLoader
import os
import sys

SLOW_FILESYSTEMS = ('9p', 'drvfs', 'virtiofs', 'cifs', 'smb3', 'nfs', 'nfs4')
WORKERS = 16
MAX_SOURCE_BYTES = 1048576


def filesystem_type(path, mounts):
    """The type of the mount that holds path, from the text of /proc/self/mountinfo."""
    best, found = -1, None
    for line in mounts.splitlines():
        fields, _, source = line.partition(' - ')
        point = fields.split(' ')[4]
        for escape, character in (('\\040', ' '), ('\\011', '\t'), ('\\012', '\n'), ('\\134', '\\')):
            point = point.replace(escape, character)
        # A later mount on the same directory hides the earlier one.
        if (path == point or path.startswith(point.rstrip('/') + '/')) and len(point) >= best:
            best, found = len(point), source.split(' ')[0]
    return found


def on_slow_filesystem(path):
    """Whether single file operations are slow there; False when the system does not say."""
    try:
        with open('/proc/self/mountinfo', encoding='utf-8', errors='surrogateescape') as handle:
            kind = filesystem_type(str(path), handle.read()) or ''
    except (OSError, IndexError):
        return False
    return kind in SLOW_FILESYSTEMS or kind.startswith('fuse')


def read_all(paths, read, workers):
    """Apply read to every path and keep the order; the first failure in that order is raised."""
    results = [None] * len(paths)

    def work(offset):
        for index in range(offset, len(paths), workers):
            try:
                results[index] = (read(paths[index]), None)
            except Exception as error:
                results[index] = (None, error)

    threads = []
    if workers > 1:
        import threading
        threads = [threading.Thread(target=work, args=(offset,)) for offset in range(1, workers)]
    for offset, thread in enumerate(threads, 1):
        try:
            thread.start()
        except RuntimeError:
            # The system refuses more threads; do this share here.
            work(offset)
    work(0)
    for thread in threads:
        if thread.ident is not None:
            thread.join()
    for _, error in results:
        if error is not None:
            raise error
    return [value for value, _ in results]


class HeldSource(SourceFileLoader):
    """The ordinary source loader, given bytes that were already read; it neither reads nor writes bytecode."""

    def __init__(self, fullname, path, data):
        super().__init__(fullname, path)
        self.data = data

    def path_stats(self, path):
        raise OSError('no file times: the source is already in memory')

    def get_data(self, path):
        if path != self.path:
            raise OSError('only the held source is available: ' + str(path))
        return self.data


class PackageSources:
    """Find modules of this package in sources read together at the first request."""

    def __init__(self, directory):
        self.directory = directory
        self.sources = None

    def read(self, name):
        """A module's bytes, or None to leave an unusual file to the ordinary import."""
        from .fsio import read_bounded
        try:
            return read_bounded(os.path.join(self.directory, name), MAX_SOURCE_BYTES)[0]
        except (OSError, ValueError):
            return None

    def find_spec(self, fullname, path=None, target=None):
        package, _, name = fullname.partition('.')
        if package != __package__ or not name or '.' in name:
            return None
        if self.sources is None:
            # Reading the sources needs fsio, so that one module still comes from the ordinary import.
            self.sources = {}
            from . import fsio  # noqa: F401
            names = sorted(entry for entry in os.listdir(self.directory) if entry.endswith('.py'))
            self.sources = dict(zip(names, read_all(names, self.read, WORKERS)))
        data = self.sources.get(name + '.py')
        if data is None:
            return None
        origin = os.path.join(self.directory, name + '.py')
        spec = ModuleSpec(fullname, HeldSource(fullname, origin, data), origin=origin)
        spec.has_location = True
        return spec


def install():
    """Use the parallel reading for the modules still to be imported, on slow file systems only."""
    directory = os.path.dirname(os.path.realpath(__file__))
    if on_slow_filesystem(directory):
        sys.meta_path.insert(0, PackageSources(directory))
