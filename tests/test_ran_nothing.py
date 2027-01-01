"""A failing status counts as red only when the runner ran a declared test that failed."""
import json
from pathlib import Path
import sys
import unittest

from test_draft_in_mission import DRAFT, DraftFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control.validation_tier import grade, ran_nothing  # noqa: E402

DISCOVER = ['python3', '-B', '-m', 'unittest', 'discover', '-s', 'tests']
# The class exists only beside the implementation, so without it the runner finds no test.
HIDDEN = ('import os\nimport unittest\nif os.path.exists("new.py"):\n    class T(unittest.TestCase):\n'
          '        def test_one(self):\n            self.assertEqual(1, 1)\n')
LOCAL = 'import unittest\n\n\nclass L(unittest.TestCase):\n    def test_data(self):\n        self.assertEqual(open("local.txt").read(), "data")\n'


class Fixture(DraftFixture):
    def begin(self, test, ignored=''):
        self.repository()
        (self.work / '.gitignore').write_text('.mission/\n__pycache__/\n' + ignored, encoding='utf-8')
        (self.work / 'tests').mkdir()
        self.git('add', '.')
        self.git('commit', '-q', '--allow-empty', '-m', 'ignore')
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        step = data['steps'][0]
        step['verify'], step['effects']['writes'] = [['exit0', *DISCOVER]], ['new.py', test]
        step['test_first'] = {'command': DISCOVER, 'test_paths': [test]}
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')

    def write(self, name, text):
        (self.work / name).write_text(text, encoding='utf-8')


class RedNeedsATest(Fixture):
    def test_a_missing_test_file_is_asked_for(self):
        self.begin('tests/test_new.py')
        result = self.call('red', '--step', 'fix')
        self.assertEqual(result.returncode, 1)
        self.assertIn('no declared test file exists yet (tests/test_new.py)', result.stderr)
        self.assertEqual(json.loads(self.ok('status').stdout)['next_action']['argv'][0], 'red')

    def test_a_run_without_tests_is_not_red(self):
        self.begin('tests/test_new.py')
        self.write('tests/test_new.py', HIDDEN)
        result = self.call('red', '--step', 'fix')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        # Python before 3.12 reports success for no tests.
        self.assertTrue('ran no tests' in result.stderr or 'command passed' in result.stderr, result.stderr)
        self.write('new.py', 'VALUE = 1\n')
        proof = json.loads(self.call('prove', '--step', 'fix').stdout.splitlines()[-1])
        self.assertEqual(proof['result'], 'inconclusive', proof)

    def test_a_test_that_cannot_import_the_missing_code_is_red(self):
        self.begin('tests/test_new.py')
        self.write('tests/test_new.py', 'import unittest\nimport new\n')
        self.ok('red', '--step', 'fix')

    def test_a_declared_test_that_git_ignores_must_pass_in_the_control_first(self):
        self.begin('tests/test_local.py', 'local.txt\ntests/test_local.py\n')
        self.write('tests/test_old.py', 'import unittest\n\n\nclass O(unittest.TestCase):\n    def test_old(self):\n        pass\n')
        self.write('tests/test_local.py', LOCAL)
        self.write('local.txt', 'data')
        self.write('new.py', 'VALUE = 1\n')
        proof = json.loads(self.call('prove', '--step', 'fix').stdout.splitlines()[-1])
        self.assertEqual(proof['result'], 'inconclusive', proof)
        self.assertIn('did not pass in the copy', proof['reason'])


class Counts(unittest.TestCase):
    def nothing(self, output, *command):
        return ran_nothing(grade(['exit0', *command], output, require_tests=True))

    def test_only_a_summary_without_any_test_counts_as_nothing(self):
        for output in ('no tests ran in 0.01s', '3 deselected in 0.02s', '2 skipped in 0.02s'):
            self.assertTrue(self.nothing(output, 'pytest'), output)
        for output in ('1 error in 0.10s', '3 deselected, 1 error in 0.10s', '1 skipped, 2 errors in 0.10s', '1 failed in 0.10s', 'SyntaxError'):
            self.assertFalse(self.nothing(output, 'pytest'), output)
        self.assertTrue(self.nothing('Ran 0 tests in 0.000s\n\nNO TESTS RAN', 'python3', '-m', 'unittest'))
        self.assertFalse(self.nothing('Ran 0 tests in 0.000s\n\nFAILED (errors=1)', 'python3', '-m', 'unittest'))
        self.assertFalse(self.nothing('wrong value', 'python3', 'check.py'))


if __name__ == '__main__':
    unittest.main()
