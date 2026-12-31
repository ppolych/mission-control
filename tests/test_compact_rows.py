"""The compact handoff shows open work and open findings, not finished rows."""
import json
from pathlib import Path
import sys

from test_finding_lifecycle import FindingFixture
from v3_fixture import V3Fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control.compact_handoff import compact_handoff  # noqa: E402


class CompactRows(V3Fixture):
    def test_the_goal_and_constraints_can_be_checked_after_an_interruption(self):
        self.data['constraints'] = ['keep the public interface']
        self.init()
        report = self.compact()
        self.assertEqual((report['goal'], report['constraints']), (self.data['mission'], ['keep the public interface']))

    def compact(self):
        return json.loads(self.call('handoff', '--compact').stdout)

    def test_finished_rows_are_counted_but_not_listed(self):
        self.data['steps'].append(dict(self.data['steps'][0], id='two'))
        self.init()
        self.complete()
        report = self.compact()
        self.assertEqual(list(report['steps']), ['two'])
        self.assertEqual(report['step_counts'], {'completed': 1, 'pending': 1})
        self.assertEqual(report['omitted_steps'], 1)
        self.assertEqual(report['next_ready_step'], 'two')

    def test_a_finished_row_that_still_needs_a_decision_stays(self):
        self.data['steps'] = [dict(self.data['steps'][0], id=name) for name in ('one', 'two', 'three', 'four')]
        self.init()
        report = json.loads(self.call('handoff').stdout)
        for row, field in zip(report['steps'].values(), ('needs_revalidation', 'recovery_required', 'approval_denied', None)):
            row.update(status='completed', suggested_action='inspect_goal_coverage')
            if field:
                row[field] = True
        self.assertEqual(list(compact_handoff(report)['steps']), ['one', 'two', 'three'])


class CompactFindings(FindingFixture):
    def summary(self, *flags):
        return json.loads(self.ok('handoff', *flags).stdout)['completion_summary']['acceptance_panel']

    def test_an_open_finding_can_be_decided_from_the_compact_handoff(self):
        self.finished()
        self.assertEqual(self.reply('review-record', self.finding()).returncode, 0)
        panel = self.summary('--compact')
        self.assertEqual(panel['evidence_digest'], self.panel()['evidence_digest'])
        self.assertEqual(panel['open_findings'], [{'id': self.panel()['findings'][0]['id'], 'title': 'Incorrect value',
                                                   'severity': 'P1', 'disposition': 'confirmed'}])
        result = self.call('finding-record', '--finding', panel['open_findings'][0]['id'], '--digest', panel['evidence_digest'],
                           '--disposition', 'false', '--evidence-ref', 'check:fix:0', '--rationale', 'Checked the cited behavior')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.summary('--compact')['open_findings'], [])

    def test_compact_lists_five_open_findings_and_counts_the_rest(self):
        self.finished()
        findings = [{'title': 'Case ' + str(index), 'location': 'app.py:1', 'priority': 1, 'confidence_score': 0.9,
                     'evidence_refs': ['check:fix:0']} for index in range(7)]
        reply = json.dumps({'findings': findings, 'overall_correctness': 'patch is incorrect'})
        self.assertEqual(self.reply('review-record', reply).returncode, 0)
        self.assertEqual(len(self.summary()['open_findings']), 7)
        compact = self.summary('--compact')
        self.assertEqual((len(compact['open_findings']), compact['omitted_findings'], compact['blocking_findings']), (5, 2, 7))
