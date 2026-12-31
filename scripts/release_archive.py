"""Deterministic source archives with an embedded file manifest."""
import hashlib
from pathlib import Path
import stat
import zipfile

ROOT_FILES = ('VERSION', 'SKILL.md', 'README.md', 'AGENTS.md', 'CHANGELOG.md', '.gitignore', '.gitattributes')
DIRECTORIES = ('scripts', 'references', 'templates', 'tests', 'evals')


def source_files(root):
    paths = [root / name for name in ROOT_FILES]
    for name in DIRECTORIES:
        for path in (root / name).rglob('*'):
            parts = path.relative_to(root).parts
            if any(part.startswith('.') or part == '__pycache__' for part in parts):
                continue
            if path.is_symlink():
                raise ValueError('Refusing release source symlink: ' + str(path))
            if (path.is_file() and path.suffix not in ('.pyc', '.pyo', '.zip')
                    and not path.name.endswith('.zip.sha256')):
                paths.append(path)
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise ValueError('Release requires regular source files')
    return sorted(paths)


def write_archive(root, destination):
    entries = []
    manifest = []
    for path in source_files(root):
        name = path.relative_to(root).as_posix()
        data = path.read_bytes()
        # The builder's umask must not reach the archive, or equal sources would give different checksums.
        entries.append((name, data, 0o755 if path.stat().st_mode & 0o100 else 0o644))
        manifest.append(hashlib.sha256(data).hexdigest() + '  ' + name)
    entries.append(('MANIFEST.sha256', ('\n'.join(manifest) + '\n').encode(), 0o644))
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data, mode in entries:
            info = zipfile.ZipInfo('mission-control/' + name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data, compresslevel=9)
    return len(entries)


def check_manifest(archive):
    prefix = 'mission-control/'
    manifest_path = prefix + 'MANIFEST.sha256'
    names = archive.namelist()
    members = set(names)
    if manifest_path not in members or len(names) != len(members):
        raise ValueError('Release manifest is missing or ZIP contains duplicate members')
    if archive.testzip() is not None:
        raise ValueError('Corrupt release ZIP')
    members.remove(manifest_path)
    manifest = archive.read(manifest_path).decode('utf-8')
    for line in manifest.splitlines():
        expected, name = line.split('  ', 1)
        member = prefix + name
        if member not in members:
            raise ValueError('Release manifest contains a duplicate or missing member: ' + name)
        members.remove(member)
        if hashlib.sha256(archive.read(member)).hexdigest() != expected:
            raise ValueError('Release manifest mismatch: ' + name)
    if members:
        raise ValueError('Release manifest omits ZIP members: ' + ', '.join(sorted(members)[:5]))
