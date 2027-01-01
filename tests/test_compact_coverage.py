"""The compact coverage report shows open criteria and stale steps, and counts the rest."""
import json
from pathlib import Path
import sys
import unittest

from v3_fixture import V3Fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control.compact_handoff import compact_coverage  # noqa: E402


class CompactCoverage(V3Fixture):
    def setUp(self):
        super().setUp()
        first = self.data['steps'][0]
        first.update(verify=[['file', 'one.txt']], effects=dict(first['effects'], writes=['one.txt']))
        self.data['steps'].append(dict(first, id='two', acceptance_refs=['AC-2'], verify=[['exit0', 'true']],
                                       effects=dict(first['effects'], writes=[])))
        self.data['acceptance'].append({'id': 'AC-2', 'description': 'second'})
        self.init()
        (self.root / 'one.txt').write_text('one')
        self.complete()

    def coverage(self, *flags):
        result = self.call('coverage', *flags)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_supported_criteria_are_only_counted(self):
        self.assertEqual(self.review().returncode, 0)
        report = self.coverage('--compact')
        self.assertEqual(report['counts'], {'supported': 1, 'unverified': 1})
        self.assertEqual([row['id'] for row in report['criteria']], ['AC-2'])
        self.assertEqual((report['all_supported'], report['stale_steps'], report['omitted_open_criteria']), (False, [], 0))

    def test_a_changed_output_names_the_stale_step_and_keeps_the_old_judgment(self):
        self.assertEqual(self.review().returncode, 0)
        (self.root / 'one.txt').write_text('changed')
        report = self.coverage('--compact')
        row = report['criteria'][0]
        self.assertEqual((row['id'], row['status'], row['stale']), ('AC-1', 'unverified', True))
        self.assertEqual(sorted(row['review']), ['evidence_refs', 'rationale', 'verdict'])
        self.assertEqual((report['stale_steps'], report['counts']['stale']), (['one'], 1))

    def test_long_texts_are_cut_and_quotes_left_out(self):
        long = 'word ' * 60
        rows = [{'id': 'AC-1', 'description': long, 'quotes': ['said'], 'status': 'unverified', 'stale': True,
                 'review': {'verdict': 'supported', 'rationale': long, 'evidence_refs': ['check:one:0'], 'signature': 'x'}}]
        row = compact_coverage({'criteria': rows, 'all_supported': False, 'stale_steps': []})['criteria'][0]
        self.assertEqual((len(row['description']) < 130, row['description'][-9:], 'quotes' in row), (True, ' word ...', False))
        self.assertEqual((row['review']['rationale'], row['review']['evidence_refs']), (row['description'], ['check:one:0']))
        self.assertEqual(rows[0]['review']['rationale'], long)

    def test_it_is_read_only_and_the_full_report_is_unchanged(self):
        self.assertEqual(self.review().returncode, 0)
        path = self.mission / 'state/progress.json'
        before = path.read_bytes()
        self.coverage('--compact')
        self.assertEqual(path.read_bytes(), before)
        full = self.coverage()
        self.assertEqual(sorted(full), ['all_supported', 'criteria'])
        self.assertIn('signature', full['criteria'][0]['review'])

    def test_other_commands_still_refuse_the_flag(self):
        result = self.call('history', '--compact')
        self.assertEqual(result.returncode, 2)
        self.assertIn('--compact is only for handoff, status and coverage', result.stderr)

    def test_a_compact_status_is_the_compact_handoff(self):
        self.assertEqual(self.call('status', '--compact').stdout, self.call('handoff', '--compact').stdout)
        self.assertEqual(list(json.loads(self.call('status').stdout))[0], 'next_action')


class Projection(unittest.TestCase):
    def test_a_long_list_is_cut_with_a_count_and_exact_receipt_problems_stay(self):
        rows = [{'id': str(number), 'status': 'unverified', 'stale': False, 'review': None} for number in range(12)]
        rows.append({'id': 'x', 'status': 'supported', 'stale': True, 'review': None})
        issues = {'last': {'reason': 'changed', 'fields': ['toolchain']}}
        report = compact_coverage({'criteria': rows, 'all_supported': False, 'stale_steps': ['last'],
                                   'invalid_validation': ['last'], 'validation_issues': issues})
        self.assertEqual((len(report['criteria']), report['omitted_open_criteria']), (10, 3))
        self.assertEqual(report['counts'], {'unverified': 12, 'stale': 1})
        self.assertEqual((report['validation_issues'], report['invalid_validation']), (issues, ['last']))


if __name__ == '__main__':
    unittest.main()
