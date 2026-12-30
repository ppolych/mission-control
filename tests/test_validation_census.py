"""Check individual test outcomes, including substitutions with a plausible aggregate."""
import json
from pathlib import Path
import sys
import unittest

from v3_fixture import V3Fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

TESTS = '''import unittest
class Examples(unittest.TestCase):
    def test_one(self): self.assertTrue(True)
    def test_two(self): self.assertTrue(True)
'''
FIRST = 'test_sample.Examples.test_one'
SECOND = 'test_sample.Examples.test_two'


class Census(V3Fixture):
    def setUp(self):
        super().setUp()
        self.step = self.data['steps'][0]
        self.step['verify'] = [['exit0', 'python3', '-B', '-m', 'unittest', '-v', 'test_sample']]
        self.step['validation'] = {'census': {'0': {'expected': [FIRST, SECOND]}}}

    def run_suite(self, source, code):
        (self.root / 'test_sample.py').write_text(source, encoding='utf-8')
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        result = self.call('verify', '--step', 'one')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return self.state()['steps']['one']['evidence'][0]['census']

    def test_truncated_digest_capture_cannot_certify_a_complete_census(self):
        self.step['validation']['output_digest'] = [0]
        census = self.run_suite("print('x' * 600000)\n" + TESTS, 1)
        self.assertFalse(census['satisfied'])
        self.assertFalse(census['complete'])
        result = self.state()['steps']['one']['evidence'][0]
        self.assertTrue(result['output_digest']['truncated'])

    def test_missing_required_test_despite_same_count(self):
        census = self.run_suite(TESTS.replace('test_two', 'test_other'), 1)
        self.assertEqual(census['missing'], [SECOND])
        self.assertEqual(census['passed'], 2)
        self.assertEqual(census['executed'], 2)
        self.assertEqual(self.review().returncode, 2)

    def test_unittest_docstring_still_names_the_executed_case(self):
        source = TESTS.replace('def test_one(self): self.assertTrue(True)',
                               'def test_one(self):\n        """Check named case"""\n        self.assertTrue(True)')
        census = self.run_suite(source, 0)
        self.assertEqual(census['outcomes'], {FIRST: 'pass', SECOND: 'pass'})

    def test_runner_skips_do_not_satisfy_required_test(self):
        census = self.run_suite(TESTS.replace('def test_two', '@unittest.skip("unavailable")\n    def test_two'), 1)
        self.assertEqual(census['skipped'], 1)
        self.assertEqual(census['executed'], 1)
        self.assertEqual(census['unmet'], [SECOND])

    def test_explicit_skip_is_retained_and_separate_from_passes(self):
        self.step['validation']['census']['0']['skips'] = {SECOND: 'Only available on the target host'}
        census = self.run_suite(TESTS.replace('def test_two', '@unittest.skip("host")\n    def test_two'), 0)
        self.assertEqual(census['skip_reasons'][SECOND], 'Only available on the target host')
        self.assertEqual(census['passed'], 1)
        self.assertEqual(census['missing'], [])
        self.assertEqual(census['unmet'], [])

    def test_nonzero_exit_keeps_failed_test_outcomes(self):
        census = self.run_suite(TESTS.replace('assertTrue(True)', 'assertTrue(False)', 1), 1)
        self.assertEqual(census['failed'], 1)
        self.assertEqual(census['passed'], 1)

    def test_oversized_count_is_recorded_as_incomplete_without_losing_recovery(self):
        source = TESTS.replace('def test_one(self): self.assertTrue(True)',
                               "def test_one(self): print('Ran ' + '9'*5000 + ' tests in 0.1s')")
        census = self.run_suite(source, 1)
        self.assertFalse(census['complete'])
        self.assertTrue(self.state()['steps']['one']['recovery_required'])

    def test_unsupported_runner_and_invalid_expectations_are_refused_at_draft_time(self):
        for command, expected in ((['echo', 'passed'], [FIRST]), (['python3', '-m', 'unittest'], [FIRST]),
                                  (['python3', '-m', 'unittest', '-v'], [FIRST, FIRST])):
            self.step['verify'] = [['exit0', *command]]
            self.step['validation']['census']['0']['expected'] = expected
            self.contract.write_text(json.dumps(self.data))
            self.assertEqual(self.call('validate', '--contract', str(self.contract)).returncode, 2)


class RunnerOutput(unittest.TestCase):
    def test_libtest_ignores_captured_stdout_and_requires_current_suite_rows(self):
        from mission_control.census import reconcile
        command = ['exit0', 'cargo', 'test']
        output = ('running 1 test\ntest actual ... ok\nsuccesses:\n---- actual stdout ----\n'
                  'test missing ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored\n')
        self.assertTrue(reconcile(command, output, {'expected': ['actual']})['satisfied'])
        self.assertFalse(reconcile(command, output, {'expected': ['missing']})['satisfied'])

    def test_conflicting_runner_summaries_do_not_satisfy_census(self):
        from mission_control.census import reconcile
        examples = [
            (['exit0', 'python3', '-m', 'unittest', '-v'],
             'test_x (x.test_x) ... ok\nRan 1 test in 0s\nOK (failures=1, failures=0)\n', 'x.test_x'),
            (['exit0', 'cargo', 'test'], 'running 1 test\ntest actual ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored; 1 failed\n', 'actual'),
            (['exit0', 'pytest', '-v'], 'a.py::test_a PASSED [100%]\n1 failed in 1.0s\n1 passed in 1.0s\n', 'a.py::test_a'),
            (['exit0', 'cargo', 'test'], 'running 1 test\ntest a ... ok\ntest result: FAILED. 1 passed; 0 failed; 0 ignored\n', 'a'),
            (['exit0', 'go', 'test', '-json'], '{"Action":"run","Package":"m","Test":"A"}\n'
             '{"Action":"pass","Package":"m","Test":"A"}\n{"Action":"skip","Package":"m"}\n', 'm::A'),
        ]
        for check, output, name in examples:
            with self.subTest(check=check):
                self.assertFalse(reconcile(check, output, {'expected': [name]})['satisfied'])

    def test_go_json_requires_terminal_test_events_and_a_package_result(self):
        from mission_control.census import reconcile
        command = ['exit0', 'go', 'test', '-json', '.']
        output = '\n'.join(json.dumps(row) for row in [
            {'Action': 'run', 'Package': 'm', 'Test': 'TestOne'},
            {'Action': 'pass', 'Package': 'm', 'Test': 'TestOne'},
            {'Action': 'pass', 'Package': 'm'}])
        expected = {'expected': ['m::TestOne']}
        self.assertTrue(reconcile(command, output, expected)['satisfied'])
        self.assertFalse(reconcile(command, output.splitlines()[0] + '\n' + output, expected)['satisfied'])
        self.assertFalse(reconcile(command, output.rsplit('\n', 1)[0], expected)['satisfied'])
        self.assertFalse(reconcile(command, output, {'expected': ['m::TestTwo']})['satisfied'])

    def test_go_conflicting_json_fields_and_failed_build_cannot_certify(self):
        from mission_control.census import reconcile
        command = ['exit0', 'go', 'test', '-json', '.']
        required = {'expected': ['m::TestOne']}
        prefix = '{"Action":"run","Package":"m","Test":"TestOne"}\n'
        suffix = '\n{"Action":"pass","Package":"m"}'
        for line in ('{"Action":"fail","Action":"pass","Package":"m","Test":"TestOne"}',
                     '{"Action":"build-fail","Package":"m"}\n{"Action":"pass","Package":"m","Test":"TestOne"}'):
            with self.subTest(line=line):
                result = reconcile(command, prefix + line + suffix, required)
                self.assertFalse(result['complete'])
                self.assertFalse(result['satisfied'])

    def test_truncation_or_forged_aggregate_never_satisfies_census(self):
        from mission_control.census import reconcile
        command = ['exit0', 'python3', '-m', 'unittest', '-v']
        output = 'test_one (test_sample.Examples.test_one) ... ok\nRan 2 tests in 0.001s\nOK\n'
        self.assertFalse(reconcile(command, output, {'expected': [FIRST]})['satisfied'])
        self.assertFalse(reconcile(command, output.replace('Ran 2', 'Ran 1'), {'expected': [FIRST]}, truncated=True)['satisfied'])
