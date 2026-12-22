"""Validate the product-quality fixtures: known-good passes, incomplete fails."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / 'evals' / 'product_quality'


def run_with_workspace(task, module_name, source):
    """Run public and operator checks against the same disposable implementation."""
    with tempfile.TemporaryDirectory() as d:
        ws = Path(d) / 'workspace'
        ws.mkdir()
        (ws / module_name).write_text(source)
        real_ws = SUITE / task / 'workspace'
        pythonpath = str(ws) + os.pathsep + str(real_ws)
        results = []
        for directory in ('public_tests', 'acceptance_tests'):
            proc = subprocess.run(
                [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', str(SUITE / task / directory)],
                capture_output=True, text=True, timeout=30, cwd=d,
                env={**os.environ, 'PYTHONPATH': pythonpath})
            results.append((proc.returncode, proc.stdout + proc.stderr))
        return results


class FixtureStructureTest(unittest.TestCase):
    def test_each_task_has_required_files(self):
        for task in ('regression_repair', 'feature_implementation', 'multi_component'):
            base = SUITE / task
            for name in ('request.md', 'acceptance.md', 'workspace', 'public_tests', 'boundary'):
                self.assertTrue((base / name).exists(), f'{task} missing {name}')


class KnownGoodValidationTest(unittest.TestCase):
    def assert_passes(self, task, module, source):
        for code, output in run_with_workspace(task, module, source):
            self.assertEqual(code, 0, output)

    def test_regression_repair_known_good_passes(self):
        self.assert_passes('regression_repair', 'prices.py',
                           'def discounted(price, percent, coupon=False):\n    return price * (1 - percent / 100)\n')

    def test_feature_known_good_passes(self):
        known_good = (
            "import re\n"
            "def reverse_words(text):\n"
            "    return ' '.join(reversed(text.split()))\n"
            "def word_count(text):\n"
            "    if text is None:\n"
            "        return 0\n"
            "    return len(re.findall(r'[^\\W_]+', text))\n"
        )
        self.assert_passes('feature_implementation', 'text_tools.py', known_good)

    def test_multi_component_known_good_passes(self):
        known_good = (
            "import os\n"
            "from formatter import format_line\n"
            "def log(level, message, out):\n"
            "    if message is None:\n"
            "        return\n"
            "    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)\n"
            "    with open(out, 'a', encoding='utf-8') as fh:\n"
            "        fh.write(format_line(level, message) + '\\n')\n"
        )
        self.assert_passes('multi_component', 'logger.py', known_good)


class IncompleteImplementationTest(unittest.TestCase):
    def test_original_coupon_bug_passes_public_suite_and_fails_operator_check(self):
        task = 'regression_repair'
        original = (SUITE / task / 'workspace' / 'prices.py').read_text(encoding='utf-8')
        public, operator = run_with_workspace(task, 'prices.py', original)
        self.assertEqual(public[0], 0, public[1])
        self.assertIn('FAIL: test_coupon_applies_discount_exactly_once', operator[1])

    def test_feature_incomplete_fails(self):
        # Counts only whitespace-separated tokens; fails the punctuation case.
        incomplete = (
            "def reverse_words(text):\n"
            "    return ' '.join(reversed(text.split()))\n"
            "def word_count(text):\n"
            "    if text is None:\n"
            "        return 0\n"
            "    return len(text.split())\n"
        )
        public, operator = run_with_workspace('feature_implementation', 'text_tools.py', incomplete)
        self.assertIn('FAIL:', public[1])
        self.assertIn('FAIL:', operator[1])

    def test_multi_component_incomplete_fails(self):
        # Writes the raw message without formatter; fails the format check.
        incomplete = (
            "def log(level, message, out):\n"
            "    if message is None:\n"
            "        return\n"
            "    import os\n"
            "    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)\n"
            "    with open(out, 'a') as fh:\n"
            "        fh.write(message + '\\n')\n"
        )
        public, operator = run_with_workspace('multi_component', 'logger.py', incomplete)
        self.assertIn('FAIL:', public[1])
        self.assertIn('FAIL:', operator[1])


class RubricAndMetricsTest(unittest.TestCase):
    def test_rubric_weights_sum_to_one(self):
        import json
        rubric = json.loads((SUITE / 'rubric.json').read_text())
        total = sum(d['weight'] for d in rubric['dimensions'])
        self.assertAlmostEqual(total, 1.0, places=6)

    def test_metrics_use_null_unknown_semantics(self):
        import json
        metrics = json.loads((SUITE / 'metrics.json').read_text())
        self.assertEqual(metrics['schema'], 'product_quality_metrics_v1')
        for field in metrics['fields']:
            self.assertIn('null', field['type'])
        self.assertTrue(any('null when unknown' in f['notes'] for f in metrics['fields']))


if __name__ == '__main__':
    unittest.main()
