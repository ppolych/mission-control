"""Regression tests for the shared advisory completion summary in handoff."""
import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from mission_control.reports import handoff_report
import v3_fixture as fixtures


def make_state(ws):
    return {
        'contract_hash': 'abc',
        'workspace': ws,
        'last_update': '2025-01-01T00:00:00',
        'stop_reason': 'done_verified',
        'attempts': 1,
        'goal_review': {'verdict': 'pass'},
        'steps': {
            's1': {'status': 'completed', 'evidence': [{'check': 'c1', 'code': 0}]},
        },
        'journal': [],
    }


def make_contract():
    return {
        'schema_version': 3,
        'mission': 'test',
        'constraints': [],
        'steps': [
            {'id': 's1', 'depends_on': [], 'acceptance_refs': ['AC-1'],
             'verify': [['file', 'out.txt']],
             'effects': {'writes': ['out.txt'], 'reads': [], 'network': 'none',
                         'external_actions': [], 'reversible': True}},
        ],
        'acceptance': [{'id': 'AC-1', 'description': 'x'}],
    }


class CompletionSummaryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_handoff_includes_completion_summary(self):
        report = handoff_report(make_contract(), make_state(self._tmp.name), self.root)
        summary = report.get('completion_summary')
        self.assertIsNotNone(summary, 'handoff must include completion_summary')
        self.assertEqual(summary['exit_label'], 'done_verified')
        self.assertEqual(summary['goal_review'], 'pass')
        self.assertEqual(summary['completed_steps'], 1)
        self.assertEqual(summary['total_steps'], 1)

    def test_acceptance_counts_present(self):
        report = handoff_report(make_contract(), make_state(self._tmp.name), self.root)
        acc = report['completion_summary']['acceptance']
        for key in ('supported', 'unmet', 'unverified', 'stale'):
            self.assertIn(key, acc)

    def test_missing_goal_review_prominent(self):
        state = make_state(self._tmp.name)
        state['goal_review'] = {}
        report = handoff_report(make_contract(), state, self.root)
        self.assertEqual(report['completion_summary']['goal_review'], 'missing')

    def test_compact_handoff_includes_completion_summary(self):
        from mission_control.compact_handoff import compact_handoff
        report = handoff_report(make_contract(), make_state(self._tmp.name), self.root)
        compact = compact_handoff(report)
        self.assertIn('completion_summary', compact)

    def test_compact_handoff_counts_limitations_for_omitted_steps(self):
        from mission_control.compact_handoff import compact_handoff
        contract = make_contract()
        state = make_state(self._tmp.name)
        for n in range(6):
            step = dict(contract['steps'][0], id=f'extra-{n}', acceptance_refs=[])
            contract['steps'].append(step)
            state['steps'][step['id']] = {
                'status': 'completed',
                'discipline_outcome': {'red_green': 'unconfirmed', 'base_proof': 'not_red', 'tests': {'tier': 'uncounted'}},
            }
        full = handoff_report(contract, state, self.root)
        summary = compact_handoff(full)['completion_summary']
        self.assertEqual(summary['regression_evidence'], {'unconfirmed': 6})
        self.assertEqual(summary['base_proof'], {'not_red': 6})
        self.assertEqual(summary['test_checks'], {'uncounted': 6})
        self.assertEqual(summary['limitation_counts']['unconfirmed_red_green'], 6)
        self.assertEqual(len(full['completion_summary']['limitations']), 18)
        self.assertLessEqual(len(summary['limitations']), 5)

    def test_reports_are_read_only(self):
        # Repeated report calls must not change checkpoint or journal bytes.
        state = make_state(self._tmp.name)
        before = json.dumps(state, sort_keys=True)
        handoff_report(make_contract(), state, self.root)
        handoff_report(make_contract(), state, self.root)
        after = json.dumps(state, sort_keys=True)
        self.assertEqual(before, after)


class EvidenceAuditSummaryTest(fixtures.V3Fixture):
    def test_all_summaries_exclude_stale_review_and_leave_checkpoint_unchanged(self):
        self.data['steps'][0]['effects']['writes'] = ['result.txt']
        output = self.root / 'result.txt'
        output.write_text('reviewed', encoding='utf-8')
        self.init()
        self.complete()
        reviewed = self.review()
        self.assertEqual(reviewed.returncode, 0, reviewed.stderr)
        checkpoint = self.mission / 'state/progress.json'
        before = checkpoint.read_bytes()
        for stale in (False, True):
            if stale:
                output.write_text('changed after review', encoding='utf-8')
            for args in (('handoff',), ('handoff', '--compact'), ('evidence-audit',)):
                with self.subTest(stale=stale, command=args):
                    result = self.call(*args)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    acceptance = json.loads(result.stdout)['completion_summary']['acceptance']
                    self.assertEqual(acceptance, {'supported': int(not stale), 'stale': int(stale),
                                                  'unmet': 0, 'unverified': 0})
        self.assertEqual(checkpoint.read_bytes(), before)

    def test_evidence_audit_includes_completion_summary(self):
        self.data['steps'][0]['effects']['writes'] = ['out/result.txt']
        self.init()
        self.complete()
        self.review()
        result = self.call('evidence-audit')
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertIn('completion_summary', report)
        summary = report['completion_summary']
        self.assertIn('acceptance', summary)
        self.assertEqual(summary['total_steps'], 1)


if __name__ == '__main__':
    unittest.main()
