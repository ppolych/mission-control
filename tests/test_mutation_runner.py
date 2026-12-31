"""A hint may only change which tests run first; it can never decide that a mutant was caught or survived."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('mutation_check', ROOT / 'evals/mutation_check.py')
mutation_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mutation_check)
HEAD = 'import unittest\nclass T(unittest.TestCase):\n'


class Hints(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.copy = Path(temporary.name).resolve()
        (self.copy / 'tests').mkdir()
        self.write('test_pass.py', HEAD + '    def test_ok(self): pass\n')

    def write(self, name, text):
        (self.copy / 'tests' / name).write_text(text, encoding='utf-8')

    def judge(self, hint):
        with patch.object(mutation_check, 'run_suite', wraps=mutation_check.run_suite) as runs:
            outcome = mutation_check.judge(self.copy, hint)
        return outcome, [call.args[1] for call in runs.call_args_list]

    def test_a_right_hint_avoids_the_whole_suite(self):
        self.write('test_catch.py', HEAD + '    def test_bad(self): self.fail()\n')
        outcome, runs = self.judge('test_catch.py')
        self.assertEqual((outcome[0], runs), ('caught', ['test_catch.py']))
        self.assertEqual(mutation_check.catching_file(outcome[1]), 'test_catch.py')

    def test_a_wrong_hint_falls_back_to_the_whole_suite(self):
        self.write('test_catch.py', HEAD + '    def test_bad(self): self.fail()\n')
        outcome, runs = self.judge('test_pass.py')
        self.assertEqual((outcome[0], runs), ('caught', ['test_pass.py', 'test*.py', 'test_catch.py']))

    def test_a_missing_or_empty_hinted_file_never_counts_as_caught(self):
        self.write('test_empty.py', '')
        self.assertEqual(self.judge('test_gone.py'), (('survived', ''), ['test*.py']))
        self.assertEqual(self.judge('test_empty.py'), (('survived', ''), ['test_empty.py', 'test*.py']))
        self.assertEqual(self.judge(None), (('survived', ''), ['test*.py']))

    def test_a_module_that_cannot_load_names_itself(self):
        self.write('test_broken.py', 'raise RuntimeError\n')
        outcome, _ = self.judge(None)
        self.assertEqual(mutation_check.catching_file(outcome[1]), 'test_broken.py')

    def test_a_failure_caused_by_another_test_file_is_not_a_catch(self):
        self.write('test_a.py', 'import sys\nsys.polluted = True\n' + HEAD + '    def test_ok(self): pass\n')
        self.write('test_z.py', 'import sys\n' + HEAD + '    def test_order(self): self.assertFalse(hasattr(sys, "polluted"))\n')
        outcome, runs = self.judge(None)
        self.assertEqual((outcome[0], runs), ('survived', ['test*.py', 'test_z.py']))

    def test_recorded_hints_name_known_mutants_and_existing_files(self):
        hints = mutation_check.read_hints()
        self.assertTrue(hints)
        self.assertLessEqual(set(hints), {mutant[0] for mutant in mutation_check.MUTANTS})
        self.assertEqual([name for name in hints.values() if not (ROOT / 'tests' / name).is_file()], [])


if __name__ == '__main__':
    unittest.main()
