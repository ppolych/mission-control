"""Shared bounded, no-follow file reads and durable atomic replacement."""
import fcntl
import os
import stat


def open_directory_chain(root, parts):
    """Open root and each directory in parts without following symlinks; the caller closes it."""
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
    except BaseException:
        os.close(directory)
        raise
    return directory


def below_a_file(root, parts):
    """True when a parent of the path is a regular file, so the path is absent; a linked parent is not."""
    current = str(root)
    for part in parts[:-1]:
        current = os.path.join(current, part)
        try:
            mode = os.lstat(current).st_mode
        except OSError:
            return False
        if not stat.S_ISDIR(mode):
            return stat.S_ISREG(mode)
    return False


def read_bounded(path, cap, *, dir_fd=None):
    """Read a regular file without following it, refusing oversized or changing files."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > cap:
            raise ValueError('file is not regular or exceeds read limit')
        data = bytearray()
        while len(data) <= cap:
            part = os.read(fd, min(65536, cap + 1 - len(data)))
            if not part:
                break
            data += part
        after = os.fstat(fd)
        if len(data) > cap:
            raise ValueError('file exceeds read limit')
        if (info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('file changed during read')
        return bytes(data), stat.S_IMODE(after.st_mode)
    finally:
        os.close(fd)


def sync_file(fd):
    os.fsync(fd)
    # macOS fsync leaves data in the drive cache; F_FULLFSYNC flushes it.
    if hasattr(fcntl, 'F_FULLFSYNC'):
        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
        except OSError:
            pass


class DurabilityUncertain(OSError):
    """The rename succeeded but the directory could not be synced."""


def sync_directory(path):
    """Report a post-publication failure separately from a failed replacement."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError as error:
        raise DurabilityUncertain('published in ' + str(path) + ' but durability uncertain: ' + str(error)
                                  + '. Inspect the published state before retrying.') from error


def replace_atomically(path, data, mode=None, before_replace=None):
    """Publish bytes through a synced temporary file, then sync the directory."""
    import tempfile
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            if mode is not None:
                os.fchmod(stream.fileno(), mode)
            stream.write(data)
            stream.flush()
            sync_file(stream.fileno())
        if before_replace is not None:
            before_replace()
        os.replace(temporary, path)
        sync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
