"""Packaging invariants for the modular CLI."""
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import shutil
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]

class PackageStructure(unittest.TestCase):
    def test_python_files_stay_within_400_lines(self):
        for directory in ('scripts', 'tests', 'evals'):
            for path in (ROOT / directory).rglob('*.py'):
                self.assertLessEqual(len(path.read_text().splitlines()), 400, str(path))

    def test_engine_fingerprint_changes_with_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            shutil.copytree(ROOT / 'scripts', target / 'scripts')
            shutil.copyfile(ROOT / 'VERSION', target / 'VERSION')
            code = 'from mission_control.cache import engine_fingerprint; print(engine_fingerprint())'
            def fingerprint():
                return subprocess.check_output([sys.executable, '-c', code], cwd=target / 'scripts')
            before = fingerprint()
            with (target / 'scripts/mission_control/budgets.py').open('a') as stream:
                stream.write('\n# changed implementation\n')
            self.assertNotEqual(before, fingerprint())


class ManifestCoverage(unittest.TestCase):
    def test_manifest_must_cover_every_packaged_file_once(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        from release_archive import check_manifest

        included = b'version\n'
        row = hashlib.sha256(included).hexdigest() + '  VERSION\n'
        readme = b'readme\n'
        all_rows = row + hashlib.sha256(readme).hexdigest() + '  README.md\n'
        for manifest in (row, all_rows + row, all_rows):
            with self.subTest(manifest=manifest):
                data = io.BytesIO()
                with ZipFile(data, 'w') as archive:
                    archive.writestr('mission-control/VERSION', included)
                    archive.writestr('mission-control/README.md', readme)
                    archive.writestr('mission-control/MANIFEST.sha256', manifest)
                with ZipFile(data) as archive:
                    if manifest == all_rows:
                        check_manifest(archive)
                    else:
                        with self.assertRaisesRegex(ValueError, 'manifest'):
                            check_manifest(archive)
