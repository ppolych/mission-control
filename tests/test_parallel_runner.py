"""The parallel runner must report failures, crashes and lost tests exactly as strictly as one serial run."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PASSING = 'import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n    def test_b(self): pass\n'


class ParallelRunner(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tests = Path(temporary.name).resolve()

    def write(self, name, text):
        (self.tests / name).write_text(text, encoding='utf-8')

    def run_tests(self, *args):
        return subprocess.run([sys.executable, str(ROOT / 'evals/run_tests.py'), '--tests', str(self.tests), *args],
                              capture_output=True, text=True)

    def test_counts_every_file(self):
        self.write('test_one.py', PASSING)
        self.write('test_two.py', PASSING.replace('def test_b(self): pass', "@unittest.skip('why')\n    def test_b(self): pass"))
        result = self.run_tests('--jobs', '2')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Ran 4 tests', result.stdout)
        self.assertIn('1 skipped', result.stdout)

    def test_a_failure_is_shown_and_fails_the_run(self):
        self.write('test_one.py', PASSING)
        self.write('test_two.py', PASSING.replace('test_b(self): pass', "test_b(self): self.fail('distinct reason')"))
        result = self.run_tests()
        self.assertEqual(result.returncode, 1)
        self.assertIn('distinct reason', result.stderr)
        self.assertIn('failed files: test_two.py', result.stderr)

    def test_a_file_that_exits_early_cannot_pass(self):
        self.write('test_one.py', PASSING)
        self.write('test_two.py', PASSING.replace('test_b(self): pass', 'test_b(self):\n        import os; os._exit(0)'))
        result = self.run_tests()
        self.assertEqual(result.returncode, 1)
        self.assertIn('test_two.py', result.stderr)

    def test_an_import_error_fails(self):
        self.write('test_one.py', 'import missing_module_for_this_test\n')
        result = self.run_tests()
        self.assertEqual(result.returncode, 1)
        self.assertIn('missing_module_for_this_test', result.stderr)

    def test_a_lost_test_fails_even_when_every_file_passes(self):
        self.write('test_one.py', PASSING)
        package = self.tests / 'inner'
        package.mkdir()
        (package / '__init__.py').write_text('')
        (package / 'test_hidden.py').write_text(PASSING)
        result = self.run_tests()
        self.assertEqual(result.returncode, 1)
        self.assertIn('discovery finds 4, the files ran 2', result.stderr)

    def test_no_tests_is_not_a_pass(self):
        self.assertEqual(self.run_tests().returncode, 1)
        self.assertEqual(self.run_tests('--jobs', '0').returncode, 2)
