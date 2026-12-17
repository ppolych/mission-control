"""brief reads an untrusted workspace: it runs none of its git commands and follows none of its links."""
import os
from pathlib import Path
import sys
import unittest

from test_draft_in_mission import DraftFixture

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from mission_control.brief import DIFF_BYTES, read_new_file  # noqa: E402
from mission_control.scope_check import covered  # noqa: E402

DRAFT = '.mission/draft-contract.json'


class BriefRunsNothing(DraftFixture):
    def started(self):
        self.repository()
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')

    def test_a_textconv_command_in_repository_configuration_is_not_run(self):
        marker = self.work.parent / 'textconv-ran'
        script = self.work.parent / 'textconv.sh'
        script.write_text('#!/bin/sh\ntouch ' + str(marker) + '\ncat "$1"\n', encoding='utf-8')
        script.chmod(0o755)
        (self.work / '.git/info').mkdir(parents=True, exist_ok=True)
        (self.work / '.git/info/attributes').write_text('*.py diff=conv\n', encoding='utf-8')
        self.started()
        self.git('config', 'diff.conv.textconv', str(script))
        self.git('config', 'diff.external', str(script))
        text = self.ok('brief', '--role', 'skeptic').stdout
        self.assertFalse(marker.exists())
        self.assertIn('return 2', text)

    def test_a_clean_filter_in_repository_configuration_is_not_run(self):
        marker = self.work.parent / 'filter-ran'
        script = self.work.parent / 'filter.sh'
        script.write_text('#!/bin/sh\necho ran >> ' + str(marker) + '\ncat\n', encoding='utf-8')
        script.chmod(0o755)
        self.started()
        (self.work / '.git/info/attributes').write_text('*.py filter=evil\n', encoding='utf-8')
        self.git('config', 'filter.evil.clean', str(script))
        self.git('config', 'filter.evil.required', 'true')
        with (self.work / 'test_app.py').open('a', encoding='utf-8') as test:
            test.write('# touched\n')
        self.assertIn('return 2', self.ok('brief', '--role', 'reviewer').stdout)
        self.ok('test-first-note', '--step', 'fix', '--reason', 'implemented first')
        self.ok('verify', '--step', 'fix')
        self.assertFalse(marker.exists())

    def test_a_declared_file_swapped_for_a_link_is_not_read(self):
        secret = self.work.parent / 'secret.txt'
        secret.write_text('PRIVATE-KEY-MATERIAL\n', encoding='utf-8')
        self.repository()
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.git('rm', '-q', '--cached', 'test_app.py')
        (self.work / 'test_app.py').unlink()
        os.symlink(secret, self.work / 'test_app.py')
        text = self.ok('brief', '--role', 'reviewer').stdout
        self.assertNotIn('PRIVATE-KEY-MATERIAL', text)
        self.assertIn('links or not regular files; do not follow them: test_app.py', text)
        self.assertNotIn('for size', text)


class BoundedRead(DraftFixture):
    def test_an_oversized_file_is_refused_before_it_is_read(self):
        (self.work / 'big.txt').write_bytes(b'x' * (DIFF_BYTES + 1))
        (self.work / 'small.txt').write_bytes(b'ok')
        self.assertIsNone(read_new_file(str(self.work), 'big.txt', DIFF_BYTES))
        self.assertEqual(read_new_file(str(self.work), 'small.txt', DIFF_BYTES), b'ok')
        (self.work / 'dir').mkdir()
        os.symlink(self.work / 'dir', self.work / 'linked')
        (self.work / 'dir/inner.txt').write_bytes(b'inside')
        self.assertIsNone(read_new_file(str(self.work), 'linked/inner.txt', DIFF_BYTES))


class CoveredPaths(unittest.TestCase):
    def test_declared_paths_cover_by_component_after_normalizing(self):
        self.assertTrue(covered('src/a.go', ['./src']))
        self.assertTrue(covered('src/a', ['src//a']))
        self.assertFalse(covered('application.py', ['app']))
        self.assertFalse(covered('srcx/a.go', ['src/']))
        self.assertFalse(covered('a.go', ['.']))
