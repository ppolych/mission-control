"""Publication faults, validation diagnostics and bounded process output."""
import hashlib
import json
import os
import stat
from unittest.mock import patch

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import fsio  # noqa: E402
from v3_fixture import V3Fixture


class Publication(V3Fixture):
    def test_failed_directory_sync_reports_visible_but_uncertain_publication(self):
        target = self.root / 'progress.json'
        target.write_bytes(b'old')
        real = os.fsync

        def fail_directory(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError('directory I/O error')
            real(fd)

        with patch.object(fsio.os, 'fsync', fail_directory):
            with self.assertRaisesRegex(OSError, 'published.*durability uncertain'):
                fsio.replace_atomically(target, b'new')
        self.assertEqual(target.read_bytes(), b'new')

    def test_stage_fault_is_distinct_from_failed_destination_sync(self):
        from mission_control import publication
        dest = self.root / 'revision'
        with patch.object(fsio.os, 'fsync', side_effect=[None, OSError('stage sync')]):
            with self.assertRaisesRegex(OSError, 'staging failed'):
                publication.publish_migration(dest, {}, {})
        self.assertFalse(dest.exists())
        with patch.object(fsio.os, 'fsync', side_effect=[None, None, OSError('destination sync')]):
            with self.assertRaisesRegex(OSError, 'published.*durability uncertain'):
                publication.publish_migration(dest, {}, {})
        self.assertTrue((dest / 'contract.json').is_file())

    def test_failed_file_sync_preserves_previous_bytes(self):
        target = self.root / 'progress.json'
        target.write_bytes(b'old')
        with patch.object(fsio.os, 'fsync', side_effect=OSError('file I/O error')):
            with self.assertRaisesRegex(OSError, 'file I/O error'):
                fsio.replace_atomically(target, b'new')
        self.assertEqual(target.read_bytes(), b'old')


class VerificationStatus(V3Fixture):
    def test_incomplete_step_without_artifacts_cannot_have_current_verification(self):
        from mission_control.coverage import verification_is_current
        self.init()
        self.complete()
        step = self.data['steps'][0]
        self.assertTrue(verification_is_current(step, self.state()))
        self.assertEqual(self.call('resume').returncode, 0)
        self.assertFalse(verification_is_current(step, self.state()))
        self.assertEqual(self.call('start', '--step', 'one', '--revalidate').returncode, 0)
        self.assertFalse(verification_is_current(step, self.state()))


class ValidationDiagnostics(V3Fixture):
    def setUp(self):
        super().setUp()
        self.step = self.data['steps'][0]
        self.step['validation'] = {}
        self.source = self.root / 'source'
        self.source.write_text('original')

    def run_script(self, script, expected):
        self.step['verify'] = [['exit0', 'python3', '-c', script]]
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        result = self.call('verify', '--step', 'one')
        self.assertEqual(result.returncode, expected, result.stderr)
        return self.state()['steps']['one']['evidence'][0]

    def test_handoff_reuses_only_its_own_active_step_guidance(self):
        from mission_control import reports, validation_identity
        self.step['verify'] = [{'manual': 'Inspect result'}]
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('assess', '--step', 'one', '--check', '0', '--verdict', 'pass',
                                   '--rationale', 'Reviewed').returncode, 0)
        state = self.state()
        with patch.object(validation_identity, 'snapshot', wraps=validation_identity.snapshot) as snapshot:
            report = reports.handoff_report(self.data, state, self.mission)
            self.assertEqual(report['next_action']['action'], 'verify')
            self.assertEqual(snapshot.call_count, 1)
            self.source.write_text('changed')
            report = reports.handoff_report(self.data, state, self.mission)
            self.assertEqual(report['next_action']['action'], 'assess')
            self.assertEqual(snapshot.call_count, 2)
            self.source.unlink()
            self.source.symlink_to('missing')
            report = reports.handoff_report(self.data, state, self.mission)
            self.assertEqual(report['next_action']['action'], 'inspect_validation')
            self.assertEqual(report['next_action']['argv'], [])

    def test_changed_content_names_only_changed_dimensions(self):
        result = self.run_script("open('source','w').write('new')", 1)
        self.assertEqual(result['error_type'], 'validation_identity_changed')
        self.assertEqual(result['validation_issue'], {'reason': 'changed', 'fields': ['content', 'tree']})

    def test_lost_observation_is_distinct_from_drift(self):
        result = self.run_script("import os; os.unlink('source'); os.symlink('missing','source')", 1)
        self.assertEqual(result['error_type'], 'validation_identity_unavailable')
        self.assertEqual(result['validation_issue'], {'reason': 'unavailable', 'fields': []})

    def test_coverage_explains_stale_or_unreadable_evidence(self):
        self.init()
        self.complete()
        self.assertEqual(self.review().returncode, 0)
        self.source.write_text('new')
        report = json.loads(self.call('coverage').stdout)
        self.assertEqual(report['validation_issues']['one'], {'reason': 'changed', 'fields': ['content', 'tree']})
        self.source.unlink()
        self.source.symlink_to('missing')
        report = json.loads(self.call('coverage').stdout)
        self.assertFalse(report['all_supported'])
        self.assertEqual(report['validation_issues']['one']['reason'], 'unavailable')

    def test_capture_is_opt_in_and_hashes_all_bytes_including_stderr(self):
        self.step['validation']['output_digest'] = [0]
        script = "import os; os.write(1,b'x'*2000000); os.write(2,bytes([255,0,65]))"
        result = self.run_script(script, 0)
        raw = b'x' * 2000000 + b'\xff\0A'
        self.assertEqual(result['output_digest'], {'sha256': hashlib.sha256(raw).hexdigest(),
                                                   'bytes': len(raw), 'truncated': True})
        self.assertNotIn('x'*100, json.dumps(self.state()))

    def test_failed_process_output_is_hashed_without_persisting_the_text(self):
        self.step['validation']['output_digest'] = [0]
        result = self.run_script("import os; os.write(2,bytes([65,66,67])); raise SystemExit(4)", 1)
        self.assertEqual(result['output_digest'], {'sha256': hashlib.sha256(b'ABC').hexdigest(),
                                                   'bytes': 3, 'truncated': False})
        self.assertNotIn('ABC', json.dumps(self.state()))

    def test_failed_check_keeps_both_exit_and_drift(self):
        result = self.run_script("open('source','w').write('new'); raise SystemExit(4)", 1)
        self.assertEqual(result['command_exit_status'], 4)
        self.assertEqual(result['validation_issue']['fields'], ['content', 'tree'])

    def test_missing_process_has_no_observed_output(self):
        self.step['validation']['output_digest'] = [0]
        self.step['verify'] = [['exit0', './missing']]
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        result = self.state()['steps']['one']['evidence'][0]
        self.assertIsNone(result['output_digest'])
        self.assertEqual(result['error_type'], 'FileNotFoundError')

    def test_timed_out_capture_records_only_observed_bytes(self):
        self.step['validation']['output_digest'] = [0]
        self.step['verify_timeout'] = 1
        result = self.run_script("import os,time; os.write(1,b'abc'); time.sleep(10)", 1)
        self.assertEqual(result['error_type'], 'timeout')
        self.assertEqual(result['output_digest'], {'sha256': hashlib.sha256(b'abc').hexdigest(),
                                                   'bytes': 3, 'truncated': False})

    def test_path_fallback_executable_is_part_of_tool_identity(self):
        self.check_search_change(interpreter=False)

    def test_appearing_interpreter_changes_which_candidate_runs(self):
        self.check_search_change(interpreter=True)

    def check_search_change(self, interpreter):
        first, second = self.root / 'first', self.root / 'second'
        for directory in (first, second):
            directory.mkdir()
        loader = self.root.parent / (self.root.name + '-interpreter')
        self.addCleanup(loader.unlink, missing_ok=True)
        (first / 'tool').write_text('#!' + str(loader) + '\nexit 1\n')
        (second / 'tool').write_text('#!/bin/sh\nexit 0\n')
        for directory in (first, second):
            (directory / 'tool').chmod(0o755)
        self.step['verify'] = [['exit0', 'tool']]
        with patch.dict(os.environ, PATH=os.pathsep.join([str(first), str(second), os.environ['PATH']])):
            self.init()
            self.complete()
            self.assertEqual(self.review().returncode, 0)
            if interpreter:
                loader.symlink_to('/bin/sh')
            else:
                (second / 'tool').write_text('#!/bin/sh\nexit 1\n')
            report = json.loads(self.call('coverage').stdout)
            self.assertFalse(report['all_supported'])
            self.assertIn('toolchain', report['validation_issues']['one']['fields'])

    def test_invalid_capture_indices_refused_before_execution(self):
        for indices in ([True], [0, 0], [1], [0]):
            self.step['validation']['output_digest'] = indices
            if indices == [0] and type(indices[0]) is int:
                self.step['verify'] = [['file', 'source']]
            self.contract.write_text(json.dumps(self.data))
            result = self.call('validate', '--contract', str(self.contract))
            self.assertEqual(result.returncode, 2)
            self.assertIn('output_digest', result.stderr)
