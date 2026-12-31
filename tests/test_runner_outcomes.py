"""What a test runner printed is read as it was meant, and bytecode is not work."""
import sys
from pathlib import Path
import unittest

from gate_fixture import GateBase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control.census import reconcile  # noqa: E402
from mission_control.validation_tier import grade, shortfall  # noqa: E402


def census(argv, output, *expected):
    return reconcile(['exit0', *argv], output, {'expected': list(expected)})


class Outcomes(unittest.TestCase):
    def test_a_file_or_suite_line_is_not_a_test_count(self):
        todo = 'Test Suites: 1 passed, 1 total\nTests:       1 todo, 1 total\nSnapshots:   0 total\nTime:        0.3 s\n'
        self.assertEqual(grade(['exit0', 'npx', 'jest'], todo)['tier'], 'unknown')
        self.assertEqual(grade(['exit0', 'npx', 'vitest'], ' Test Files  1 passed (1)\n')['tier'], 'unknown')
        self.assertEqual(grade(['exit0', 'npx', 'jest'], todo.replace('1 todo', '2 passed, 1 todo'))['passed'], 2)
        self.assertEqual(grade(['exit0', 'npx', 'vitest'], '      Tests  2 passed (2)\n')['passed'], 2)

    def test_cargo_rows_with_should_panic_and_doc_tests(self):
        output = ('running 2 tests\ntest tests::plain ... ok\ntest tests::panics - should panic ... ok\n\n'
                  'test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n\n'
                  'running 1 test\ntest src/lib.rs - add (line 3) ... ok\n\n'
                  'test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s\n')
        self.assertTrue(census(['cargo', 'test'], output, 'tests::plain', 'tests::panics')['satisfied'])
        failed = output.replace('panic ... ok', 'panic ... FAILED').replace('ok. 2 passed; 0 failed', 'FAILED. 1 passed; 1 failed')
        self.assertFalse(census(['cargo', 'test'], failed, 'tests::plain')['satisfied'])

    def test_an_unrelated_unusual_name_does_not_fail_the_census(self):
        output = ('t.py::test_a PASSED [ 33%]\nt.py::test_s[a b] PASSED [ 66%]\nt.py::test_s[c::d] PASSED [100%]\n\n'
                  '==== 3 passed in 0.01s ====\n')
        self.assertTrue(census(['pytest', '-v'], output, 't.py::test_a', 't.py::test_s[c::d]')['satisfied'])
        self.assertFalse(census(['pytest', '-v'], output.replace('b] PASSED', 'b] FAILED'), 't.py::test_a')['satisfied'])
        rows = [('run', 'TestA/empty_(nil)'), ('pass', 'TestA/empty_(nil)'), ('run', 'TestB'), ('pass', 'TestB')]
        events = ''.join('{"Action":"%s","Package":"m","Test":"%s"}\n' % row for row in rows) + '{"Action":"pass","Package":"m"}\n'
        self.assertTrue(census(['go', 'test', '-json', '.'], events, 'm::TestB')['satisfied'])

    def test_a_line_ends_only_at_a_newline(self):
        rows = ['{"Action":"run","Package":"m","Test":"TestB"}', '{"Action":"output","Package":"m","Test":"TestB","Output":"x\u0085y\\n"}',
                '{"Action":"pass","Package":"m","Test":"TestB"}', '{"Action":"pass","Package":"m"}']
        for end in ('\n', '\r\n'):
            self.assertTrue(census(['go', 'test', '-json', '.'], end.join(rows) + end, 'm::TestB')['satisfied'])

    def test_skipped_subtests_do_not_hide_the_tests_that_passed(self):
        dashes = '\n' + '-' * 70 + '\n'
        plain = '.sss' + dashes + 'Ran 2 tests in 0.001s\n\nOK (skipped=3)\n'
        command = ['exit0', 'python3', '-m', 'unittest']
        self.assertEqual(grade(command, plain)['passed'], 1)
        verbose = ('test_a (t.T.test_a) ... ok\ntest_b (t.T.test_b) ... \n  test_b (t.T.test_b) (p=1) ... skipped \'x\'\n'
                   '  test_b (t.T.test_b) (p=2) ... skipped \'x\'\n' + dashes + 'Ran 2 tests in 0.001s\n\nOK (skipped=2)\n')
        self.assertEqual(grade(command, verbose)['passed'], 1)
        for only in ('s' + dashes + 'Ran 1 test in 0.001s\n\nOK (skipped=1)\n', 'Ran 1 test in 0.001s\n\nOK (skipped=1)\n'):
            record = grade(command, only)
            self.assertEqual(record['tier'], 'build_only')
            self.assertIn('skips a subTest', shortfall(record))

    def test_only_skipped_output_is_marked_by_a_line_break(self):
        import tempfile
        from mission_control import settings, test_first
        limit = settings.MAX_OBSERVED_BYTES
        with tempfile.TemporaryDirectory() as place:
            for size, breaks in ((limit + 10, 0), (2 * limit, 0), (2 * limit + 1, 1)):
                _, output = test_first.run_captured(['head', '-c', str(size), '/dev/zero'], place, 20)
                self.assertEqual((output.count('\n'), len(output)), (breaks, min(size, 2 * limit) + breaks))

    def test_a_finding_listed_twice_is_one_finding(self):
        from mission_control.findings import identify_all
        finding = {'title': 't', 'priority': 0, 'file': 'f'}
        item = {'title': 't', 'priority': 0, 'file': 'f', 'line': 3}
        self.assertEqual(len(identify_all([finding, finding], [item, dict(item)])), 1)
        self.assertEqual(len(identify_all([finding, finding], [item, dict(item, line=9)])), 2)


class Bytecode(GateBase):
    def begin(self, implementation, before, **changes):
        self.write('tests/__init__.py', '')
        self.write('pkg/sub/__init__.py', '')
        self.write('pkg/sub/core.py', before)
        self.commit(message='package')
        command = ['python3', '-m', 'unittest', 'tests.test_x']
        self.step.pop('test_first_exempt')
        self.step.update(test_first=dict({'command': command, 'test_paths': ['tests/test_x.py']}, **changes), verify=[['exit0', *command]])
        self.step['effects']['writes'] = [implementation, 'tests/test_x.py']
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)

    def write_test(self, expected, extra=''):
        self.write('tests/test_x.py', 'import unittest\nfrom pkg.sub.core import v\nclass T(unittest.TestCase):\n    def test_v(self):\n'
                   + extra + f'        self.assertEqual(v(), {expected})\n')

    def test_a_test_run_is_not_an_implementation(self):
        self.begin('pkg', 'import os\ndef v(): return int(os.path.exists("flag"))\n')
        self.write_test(1)
        self.assertEqual(self.call('red', '--step', 'one').returncode, 0)
        self.write('flag')
        refused = self.call('verify', '--step', 'one')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('implementation did not change since red', refused.stderr)

    def test_red_can_be_repeated_after_the_test_is_corrected(self):
        self.begin('pkg', 'def v(): return 1\n')
        self.write_test(3)
        self.assertEqual(self.call('red', '--step', 'one').returncode, 0)
        self.write_test(22)
        result = self.call('red', '--step', 'one')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_failure_after_long_output_is_found(self):
        self.begin('pkg/sub/core.py', 'def v(): return 1\n', failure_matches='AssertionError')
        self.write_test(2, extra='        print("l" * 1200000)\n')
        result = self.call('red', '--step', 'one')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_split_unittest_row_names_the_cause(self):
        self.step['verify'] = [['exit0', 'python3', '-B', '-m', 'unittest', '-v', 't']]
        self.step['validation'] = {'census': {'0': {'expected': ['t.T.test_a']}}}
        self.init()
        self.call('start', '--step', 'one')
        self.write()
        self.write('t.py', 'import unittest,logging\nclass T(unittest.TestCase):\n    def test_a(self): logging.warning("x")\n')
        result = self.call('verify', '--step', 'one')
        self.assertEqual(result.returncode, 1)
        self.assertIn('unittest -b', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
