"""One report or panel digest reads the workspace once; every later one and every check boundary reads it again."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

from strict_fixture import StrictFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import coverage, loader, panel, validation_identity, workspace_identity  # noqa: E402


class SharedObservation(StrictFixture):
    NAMES = ('one', 'two', 'three')

    def setUp(self):
        super().setUp()
        self.data.pop('discipline')
        self.init_repo()
        first = self.data['steps'][0]
        first.pop('test_first_exempt')
        first.update(validation={}, verify=[['file', 'input']], retry='safe')
        first['effects']['writes'] = []
        self.data['steps'] = [dict(first, id=name, effects=dict(first['effects'], reads=['ignored-' + name])) for name in self.NAMES]
        self.write('.gitignore', 'mission/\ninput.json\nignored-*\n')
        self.write('input', 'original')
        for name in self.NAMES:
            self.write('ignored-' + name, name)
        self.git('add', '-A')
        self.git('commit', '-qm', 'inputs')

    def finish_steps(self):
        self.init()
        for name in self.NAMES:
            self.assertEqual(self.call('start', '--step', name).returncode, 0)
            result = self.call('verify', '--step', name)
            self.assertEqual(result.returncode, 0, result.stderr)

    def reads(self, state):
        original = workspace_identity.file_identity
        with patch.object(workspace_identity, 'file_identity', side_effect=original) as files, \
                patch.object(validation_identity, 'executable_identity', wraps=validation_identity.executable_identity) as tools:
            report = coverage.coverage_report(self.data, state)
        return report, [call.args[1] for call in files.call_args_list], [str(call.args[0]) for call in tools.call_args_list]

    def test_each_file_and_tool_is_read_once_per_report(self):
        self.finish_steps()
        state = self.state()
        for _ in range(2):
            report, files, tools = self.reads(state)
            self.assertEqual(report['invalid_validation'], [])
            self.assertEqual(len(files), len(set(files)))
            self.assertIn('input', files)
            self.assertTrue(tools)
            self.assertEqual(len(tools), len(set(tools)))

    def test_the_next_report_sees_a_changed_file(self):
        self.finish_steps()
        state = self.state()
        self.assertEqual(self.reads(state)[0]['invalid_validation'], [])
        self.write('input', 'changed!')
        report = self.reads(state)[0]
        self.assertEqual(report['invalid_validation'], list(self.NAMES))
        self.assertIn('content', report['validation_issues']['one']['fields'])

    def test_a_shared_reading_keeps_each_steps_own_declared_inputs(self):
        self.finish_steps()
        self.write('ignored-two', 'changed')
        report = self.reads(self.state())[0]
        self.assertEqual(report['validation_issues'], {'two': {'reason': 'changed', 'fields': ['content']}})

    def test_one_unreadable_declared_input_does_not_invalidate_other_steps(self):
        self.finish_steps()
        (self.root / 'ignored-two').unlink()
        (self.root / 'ignored-two').symlink_to('input')
        report = self.reads(self.state())[0]
        self.assertEqual(report['validation_issues'], {'two': {'reason': 'unavailable', 'fields': []}})

    def test_the_byte_limit_still_applies_to_each_step(self):
        self.finish_steps()
        state = self.state()
        tracked = sum(os.path.getsize(self.root / name) for name in ('.gitignore', 'input'))
        self.write('ignored-three', 'x' * 100)
        # Either the step's own input is too large, or it leaves too little for 'input', which other steps already read.
        for spare in (50, 99):
            with self.subTest(spare=spare), patch.object(workspace_identity, 'MAX_BYTES', tracked + spare):
                report = self.reads(state)[0]
                self.assertEqual(report['validation_issues'], {'three': {'reason': 'unavailable', 'fields': []}})

    def test_a_commit_of_the_verified_tree_is_listed_once(self):
        self.write('input', 'uncommitted')
        self.finish_steps()
        self.git('commit', '-qam', 'work')
        with patch.object(workspace_identity, 'commit_tree', wraps=workspace_identity.commit_tree) as listed:
            report = self.reads(self.state())[0]
        self.assertEqual(report['invalid_validation'], [])
        self.assertEqual(listed.call_count, 1)

    def counted_files(self, action):
        original = workspace_identity.file_identity
        with patch.object(workspace_identity, 'file_identity', side_effect=original) as files:
            value = action()
        return value, [call.args[1] for call in files.call_args_list]

    def test_panel_digest_reads_each_file_once_and_sees_the_next_change(self):
        self.finish_steps()
        state = self.state()
        before, files = self.counted_files(lambda: panel.work_digest(self.data, state))
        self.assertIn('input', files)
        self.assertEqual(len(files), len(set(files)))
        self.assertEqual(panel.work_digest(self.data, state), before)
        self.write('input', 'changed!')
        self.assertNotEqual(panel.work_digest(self.data, state), before)

    def test_stale_step_list_reads_each_file_once_and_sees_the_next_change(self):
        self.finish_steps()
        state = self.state()
        stale, files = self.counted_files(lambda: coverage.stale_steps(self.data, state))
        self.assertEqual(stale, [])
        self.assertIn('input', files)
        self.assertEqual(len(files), len(set(files)))
        self.write('ignored-two', 'changed')
        self.assertEqual(coverage.stale_steps(self.data, state), ['two'])
        self.write('input', 'changed!')
        self.assertEqual(coverage.stale_steps(self.data, state), list(self.NAMES))

    def test_a_tool_is_searched_once_per_report_and_again_in_the_next(self):
        tools = self.root / 'ignored-bin'
        tools.mkdir()
        (tools / 'helper').write_text('#!/bin/sh\nexit 0\n')
        (tools / 'helper').chmod(0o755)
        for step in self.data['steps']:
            step['validation'] = {'tools': ['helper']}
        with patch.dict(os.environ, PATH=str(tools) + os.pathsep + os.environ['PATH']):
            self.finish_steps()
            state = self.state()
            with patch.object(validation_identity.os, 'access', wraps=os.access) as search:
                for reports in (1, 2):
                    self.assertEqual(coverage.coverage_report(self.data, state)['invalid_validation'], [])
                    looked = [call.args[0] for call in search.call_args_list if call.args[0] == tools / 'helper']
                    self.assertEqual(len(looked), reports)
            (tools / 'helper').write_text('#!/bin/sh\nexit 1\n')
            report = coverage.coverage_report(self.data, state)
        self.assertEqual(report['validation_issues']['three'], {'reason': 'changed', 'fields': ['toolchain']})

    def test_a_missing_tool_is_remembered_as_missing_only_within_one_reading(self):
        first = {}
        with patch.object(validation_identity.os, 'get_exec_path', return_value=[str(self.root)]) as search:
            self.assertIsNone(validation_identity.executable(self.root, 'late-tool', first))
            self.assertIsNone(validation_identity.executable(self.root, 'late-tool', first))
            self.assertEqual(search.call_count, 1)
            self.write('late-tool').chmod(0o755)
            self.assertIsNotNone(validation_identity.executable(self.root, 'late-tool', {}))

    def test_separate_receipt_checks_do_not_share_a_reading(self):
        self.finish_steps()
        state, step = self.state(), self.data['steps'][0]
        self.assertTrue(coverage.verification_is_current(step, state))
        self.write('input', 'changed!')
        self.assertFalse(coverage.verification_is_current(step, state))


class ReadTogether(StrictFixture):
    """On a slow drive files are read in parallel; the binding and every refusal stay the same."""

    def setUp(self):
        super().setUp()
        self.init_repo()
        for index in range(20):
            self.write('d%d/f%d' % (index % 3, index), str(index))
        self.step = {'effects': {'writes': ['d0/f0', 'missing'], 'reads': []}, 'verify': []}

    def measure(self, slow, MAX_FILE=workspace_identity.MAX_FILE, MAX_BYTES=workspace_identity.MAX_BYTES):
        observed = workspace_identity.Observation(self.root, None)
        with patch.object(loader, 'on_slow_filesystem', return_value=slow), \
                patch.multiple(workspace_identity, MAX_FILE=MAX_FILE, MAX_BYTES=MAX_BYTES):
            return workspace_identity.measure(observed, self.step)

    def test_the_binding_is_the_same(self):
        with patch.object(loader, 'read_all', wraps=loader.read_all) as together:
            self.assertEqual(self.measure(True), self.measure(False))
        self.assertEqual(together.call_count, 1)

    def test_refusals_are_the_same(self):
        (self.root / 'd1/link').symlink_to('f1')
        (self.root / 'd2/big').write_text('x' * 200)
        for limits in ({}, {'MAX_FILE': 100}, {'MAX_BYTES': 20}):
            refusals = []
            for slow in (True, False):
                with self.assertRaises(ValueError) as caught:
                    self.measure(slow, **limits)
                refusals.append(str(caught.exception))
            self.assertEqual(refusals[0], refusals[1])

    def test_a_later_reading_sees_a_change(self):
        before = self.measure(True)
        self.write('d1/f1', 'changed')
        self.assertNotEqual(before, self.measure(True))
