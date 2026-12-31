"""Helper commands never replace files they do not own, and they keep what others told them."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from v3_fixture import V3Fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import impact, services, store  # noqa: E402


class CacheDestination(V3Fixture):
    def save(self, target):
        report = self.root / 'report.json'
        report.write_text('{"summary": "s"}')
        (self.root / 'input.txt').write_text('i')
        return self.call('cache-save', '--source-root', str(self.root), '--query', 'q', '--policy', 'p', '--input', 'input.txt',
                         '--cache', str(target), '--report', str(report), '--redacted')

    def test_only_a_cache_record_is_replaced(self):
        self.init()
        notes = self.root / 'notes.md'
        notes.write_text('mine')
        for target in (self.mission / 'contract.json', self.mission / 'state/progress.json', notes):
            before = target.read_bytes()
            result = self.save(target)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn('replaces only an existing cache record', result.stderr)
            self.assertEqual(target.read_bytes(), before)
        for _ in range(2):
            result = self.save(self.root / 'cache.json')
            self.assertEqual(result.returncode, 0, result.stderr)


class Services(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name).resolve() / 'health.json'

    def test_a_later_failure_never_shortens_retry_after(self):
        services.service_operation(self.path, 's', 'record', 'transient', 3600, stamp=1000)
        report = services.service_operation(self.path, 's', 'record', 'transient', None, stamp=1001)
        self.assertEqual(report['retry_at'], 4600)

    def test_a_number_too_large_for_a_time_is_invalid(self):
        self.path.write_text('{"s": {"failures": [], "until": 1' + '0' * 400 + ', "probe_until": 0, "terminal": false}}')
        with self.assertRaisesRegex(ValueError, 'invalid health timing'):
            services.service_operation(self.path, 's', 'status', None, None)

    def test_a_publisher_gets_the_hash_of_its_own_content(self):
        target, mine = self.path.with_name('store.md'), self.path.with_name('mine')
        mine.write_text('mine')
        from mission_control import storage
        original = storage.persistent_lock

        class ReplacedAfterwards:
            def __init__(self, path):
                self.lock = original(path)

            def __enter__(self):
                return self.lock.__enter__()

            def __exit__(self, *error):
                self.lock.__exit__(*error)
                target.write_text('another writer')

        with patch.object(storage, 'persistent_lock', ReplacedAfterwards):
            published = store.publish_store(target, mine, 'absent')
        self.assertNotEqual(published['base_hash'], store.store_snapshot(target)[0]['base_hash'])
        self.assertEqual(published['bytes'], 4)

    def test_one_unusual_source_does_not_stop_the_search(self):
        root = self.path.parent
        (root / 'odd.py').write_text('target = ' + '-' * 60000 + '1\n')
        (root / 'plain.py').write_text('def target():\n    pass\n')
        report = impact.impact_report(root, 'target')
        self.assertEqual([row['path'] for row in report['definitions']], ['plain.py'])
        self.assertIn('odd.py', [row['path'] for row in report['references']])


class FastProof(V3Fixture):
    def test_a_new_attempt_archives_the_fast_proof(self):
        step = self.data['steps'][0]
        step.update(retry='safe', verify=[['file', 'out.txt']], validation={'fast': [0]})
        step['effects']['writes'] = ['out.txt']
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        (self.root / 'out.txt').write_text('x')
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 0)
        self.assertEqual(self.call('block', '--step', 'one', '--reason', 'r').returncode, 0)
        result = self.call('start', '--step', 'one')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum('fast_validation' in record for record in self.state()['steps']['one']['history']), 1)


class ArchiveModes(unittest.TestCase):
    def test_the_builder_umask_does_not_reach_the_archive(self):
        import release_archive
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'a.txt'
            source.write_text('a')
            archives = []
            for mode in (0o644, 0o600, 0o664):
                source.chmod(mode)
                with patch.object(release_archive, 'source_files', return_value=[source]):
                    release_archive.write_archive(root, root / 'out.zip')
                archives.append((root / 'out.zip').read_bytes())
        self.assertEqual(len(set(archives)), 1)


if __name__ == '__main__':
    sys.exit(unittest.main())
