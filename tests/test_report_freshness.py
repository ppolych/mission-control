"""One report should agree with itself and each new report must observe current evidence."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

from v3_fixture import V3Fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import coverage, observations, reports, validation_identity  # noqa: E402


class ReportFreshness(V3Fixture):
    def test_exact_receipt_checked_once_per_report_and_fresh_on_next_call(self):
        self.data['steps'][0]['validation'] = {}
        self.data['acceptance'].append({'id': 'AC-2', 'description': 'A shared requirement'})
        self.data['steps'][0]['acceptance_refs'].append('AC-2')
        source = self.root / 'input'
        source.write_text('original')
        self.init()
        self.complete()
        self.assertEqual(self.review().returncode, 0)
        self.assertEqual(self.call('criterion-review', '--criterion', 'AC-2', '--verdict', 'supported',
                                   '--rationale', 'Checked', '--evidence-ref', 'check:one:0').returncode, 0)
        self.assertEqual(self.call('finish').returncode, 0)
        state = self.state()
        with patch.object(validation_identity, 'snapshot', wraps=validation_identity.snapshot) as snapshot:
            self.assertTrue(coverage.coverage_report(self.data, state)['all_supported'])
            self.assertEqual(snapshot.call_count, 1)
            report = reports.handoff_report(self.data, state, self.mission)
            self.assertEqual(report['next_action']['action'], 'goal_review')
            self.assertEqual(snapshot.call_count, 2)
            source.write_text('changed')
            report = reports.handoff_report(self.data, state, self.mission)
            self.assertEqual(report['next_action']['action'], 'revalidate')
            self.assertEqual(report['completion_summary']['acceptance']['stale'], 2)
            self.assertEqual(snapshot.call_count, 3)

    def test_cited_file_disappearing_before_signature_cannot_be_supported(self):
        self.init()
        self.complete()
        source = self.root / 'evidence'
        source.write_text('observed')
        state = self.state()
        args = SimpleNamespace(criterion='AC-1', verdict='supported', rationale='Checked',
                               evidence_ref=['file:evidence'])
        original = observations.observe_artifact

        def disappear(workspace, name):
            value = original(workspace, name)
            source.unlink(missing_ok=True)
            return value

        with patch.object(observations, 'observe_artifact', side_effect=disappear):
            with self.assertRaisesRegex(ValueError, 'evidence file'):
                coverage.record_criterion_review(self.data, state, args)
        self.assertFalse(state.get('acceptance_reviews'))

    def test_output_changed_after_receipt_check_cannot_be_recorded_as_supported(self):
        step = self.data['steps'][0]
        step['effects']['writes'] = ['output']
        output = self.root / 'output'
        output.write_text('original')
        self.init()
        self.complete()
        state = self.state()
        args = SimpleNamespace(criterion='AC-1', verdict='supported', rationale='Checked',
                               evidence_ref=['check:one:0'])
        original = coverage.coverage_basis

        def change_before_signing(*args, **kwargs):
            output.write_text('changed')
            return original(*args, **kwargs)

        with patch.object(coverage, 'coverage_basis', side_effect=change_before_signing):
            with self.assertRaisesRegex(ValueError, 'stale'):
                coverage.record_criterion_review(self.data, state, args)
        self.assertFalse(state.get('acceptance_reviews'))

    def test_legacy_review_bound_to_absent_file_cannot_pass(self):
        self.init()
        self.complete()
        state = self.state()
        refs = ['file:missing']
        state['acceptance_reviews'] = {'AC-1': {'verdict': 'supported', 'evidence_refs': refs,
                                                  'signature': coverage.coverage_signature(self.data, state, 'AC-1', refs)}}
        report = coverage.coverage_report(self.data, state)
        self.assertFalse(report['all_supported'])
        self.assertTrue(report['criteria'][0]['stale'])

    def test_handoff_does_not_suggest_success_after_an_unreadable_review(self):
        self.init()
        self.complete()
        self.assertEqual(self.review().returncode, 0)
        with patch.object(coverage, 'coverage_basis', side_effect=OSError('unavailable')):
            from mission_control.next_action import next_action
            hint = next_action(self.data, self.state(), self.mission)
        self.assertEqual(hint['action'], 'inspect_validation')
        self.assertEqual(hint['argv'], [])

    def test_tool_aliases_are_read_once_per_binding_and_rechecked_after_change(self):
        import os
        tool = self.root / 'tool'
        tool.write_bytes(b'original')
        tool.chmod(0o755)
        alias = self.root / 'alias'
        alias.symlink_to(tool)
        step = self.data['steps'][0]
        step.update(verify=[['exit0', './tool']], validation={'tools': ['alias']})
        with patch.dict(os.environ, PATH=str(self.root)), patch.object(
                validation_identity, 'executable_identity', wraps=validation_identity.executable_identity) as read:
            first = validation_identity.toolchain(self.root, step)
            self.assertEqual(sum(Path(call.args[0]).resolve() == tool for call in read.call_args_list), 1)
            tool.write_bytes(b'changed')
            second = validation_identity.toolchain(self.root, step)
            self.assertNotEqual(first, second)
            self.assertEqual(sum(Path(call.args[0]).resolve() == tool for call in read.call_args_list), 2)
