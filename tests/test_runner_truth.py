"""What real runners print for odd runs: no test, a cancelled test, colors, mixed output and several modules."""
import json
from pathlib import Path
import shutil
import sys
import unittest

from test_draft_in_mission import DRAFT, DraftFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control.census import unittest_events  # noqa: E402
from mission_control.validation_tier import grade, plain, ran_nothing, shortfall  # noqa: E402

FILE = "# Subtest: {0}\nok 1 - {0}\n  ---\n  duration_ms: 142.8\n  type: 'test'\n  ...\n"
TOTALS = '1..1\n# tests {0}\n# suites 0\n# pass {1}\n# fail 0\n# cancelled {2}\n# skipped 0\n# todo 0\n'


def counted(output, *argv):
    return grade(['exit0', *argv], output, require_tests=True)


class Node(unittest.TestCase):
    def test_a_file_without_tests_is_no_test(self):
        """Node reports such a file, or one whose tests a name pattern leaves out, as one passing test."""
        spec = '\u2714 s p/none.test.mjs (144.2ms)\n\u2139 tests 1\n\u2139 pass 1\n\u2139 fail 0\n'
        for output in (FILE.format('none.test.js') + TOTALS.format(1, 1, 0), 'hello\n1..0\n' + FILE.format('/w/a.cjs') + TOTALS.format(1, 1, 0), spec):
            for argv in (('node', '--test'), ('npm', 'test')):
                record = counted(output, *argv)
                self.assertEqual((record['passed'], record['tier']), (0, 'build_only'), output)
                self.assertTrue(ran_nothing(record))

    def test_real_tests_beside_such_a_file_still_count(self):
        suite = ("# Subtest: x.js\n    # Subtest: works\n    ok 1 - works\n      ---\n      type: 'test'\n      ...\n    1..1\n"
                 "ok 2 - x.js\n  ---\n  type: 'suite'\n  ...\n")
        self.assertEqual(counted(FILE.format('none.test.js') + suite + TOTALS.format(2, 2, 0), 'node', '--test')['passed'], 1)
        spec = '\u25b6 x.js\n  \u2714 works (0.3ms)\n\u2714 x.js (1.3ms)\n\u2714 adds (0.1ms)\n\u2139 pass 2\n\u2139 fail 0\n'
        self.assertEqual(counted(spec, 'node', '--test')['passed'], 2)
        # An npm script may run two suites; the last summary does not count the files of the first one.
        both = FILE.format('a.js') + TOTALS.format(1, 1, 0) + '# Subtest: adds\nok 1 - adds\n' + TOTALS.format(1, 1, 0)
        self.assertEqual(counted(both, 'npm', 'test')['passed'], 1)

    def test_a_cancelled_test_did_not_pass(self):
        record = counted(TOTALS.format(1, 0, 1), 'node', '--test')
        self.assertEqual((record['failed'], ran_nothing(record)), (1, False))

    def test_a_run_that_found_no_test_ran_nothing(self):
        for output, argv in (("Could not find 'tests/ap.test.js'\n", ('node', '--test', 'tests/ap.test.js')),
                             ('npm error Missing script: "test"\n', ('npm', 'test')),
                             ('> echo "Error: no test specified" && exit 1\n\nError: no test specified\n', ('npm', 'test'))):
            self.assertTrue(ran_nothing(counted(output, *argv)), output)
        self.assertFalse(ran_nothing(counted('SyntaxError: x\n', 'npm', 'test')))


class Others(unittest.TestCase):
    def test_bun_prints_its_own_summary(self):
        output = 'app.test.js:\n(pass) adds [0.05ms]\n\n 2 pass\n 1 skip\n 0 fail\n 3 expect() calls\nRan 3 tests across 1 file. [9.00ms]\n'
        for argv in (('bun', 'test'), ('npm', 'test')):
            record = counted(output, *argv)
            self.assertEqual([record[key] for key in ('passed', 'failed', 'skipped')], [2, 0, 1])
        self.assertEqual(counted(output.replace(' 0 fail', ' 1 fail'), 'bun', 'test')['failed'], 1)

    def test_go_marks_a_result_after_text_without_a_line_end(self):
        output = '=== RUN   TestAsk\nname? --- PASS: TestAsk (0.00s)\n--- PASS: TestTwo (0.00s)\nPASS\nok  \tm\t0.01s\n'
        self.assertEqual(counted(output, 'go', 'test', '-v', './...')['passed'], 2)
        self.assertEqual(counted('say --- PASS: now\nok  \tm\t0.01s\n', 'go', 'test', '-v')['tier'], 'unknown')

    def test_maven_adds_its_modules(self):
        line = '[INFO] Tests run: {}, Failures: 0, Errors: 0, Skipped: {}'
        first = line.format(5, 0) + ', Time elapsed: 0.04 s - in a.ATest\n[INFO]\n' + line.format(5, 0) + '\n'
        self.assertEqual(counted(first + line.format(1, 0) + ', Time elapsed: 0.01 s -- in b.BTest\n' + line.format(1, 0) + '\n', 'mvn', 'test')['passed'], 6)
        record = counted(first + line.format(2, 2) + '\n', 'mvn', 'test')
        self.assertEqual((record['passed'], record['skipped']), (5, 2))

    def test_unittest_reads_only_its_own_summary(self):
        record = counted('...\n---\nRan 3 tests in 0.001s\n\nOK\nrows=3 errors=2 skipped=1\n', 'python3', '-m', 'unittest')
        self.assertEqual((record['passed'], record['failed'], record['skipped']), (3, 0, 0))
        record = counted('Ran 3 tests in 0.001s\n\nFAILED (failures=1, skipped=1, expected failures=1)\n', 'python3', '-m', 'unittest')
        self.assertEqual((record['passed'], record['failed'], record['skipped']), (1, 1, 1))

    def test_an_aborted_cargo_binary_is_not_an_empty_run(self):
        empty = 'running 0 tests\n\ntest result: ok. 0 passed; 0 failed; 0 ignored\n'
        self.assertTrue(ran_nothing(counted(empty, 'cargo', 'test')))
        self.assertFalse(ran_nothing(counted(empty + '\nrunning 1 test\nerror: test failed\n', 'cargo', 'test')))

    def test_colors_do_not_hide_a_summary(self):
        for output, argv in (('\x1b[34m\u2139 pass 3\x1b[39m\n\x1b[34m\u2139 fail 0\x1b[39m\n', ('node', '--test')),
                             ('\x1b[1mTests:       \x1b[22m\x1b[1m\x1b[32m3 passed\x1b[39m\x1b[22m, 3 total\n', ('npx', 'jest')),
                             ('\x1b[2m      Tests \x1b[22m \x1b[1m\x1b[32m3 passed\x1b[39m\x1b[22m\x1b[90m (3)\x1b[39m\n', ('npx', 'vitest')),
                             ('\x1b[32m\x1b[32m\x1b[1m3 passed\x1b[0m\x1b[32m in 0.01s\x1b[0m\x1b[0m\n', ('pytest',))):
            self.assertEqual(counted(output, *argv).get('passed'), 3, argv)
        colored = 'test_a (t.T.test_a) ... \x1b[32mok\x1b[0m\n\n---\nRan 1 test in 0.000s\n\n\x1b[32mOK \x1b[0m\n'
        self.assertEqual(unittest_events(plain(colored)), ([('t.T.test_a', 'pass')], True))


@unittest.skipUnless(shutil.which('npm') and shutil.which('node'), 'needs node and npm')
class MaskedFailure(DraftFixture):
    def test_a_script_that_hides_the_status_of_its_tests_does_not_pass(self):
        """The script "runner | tee log" ends with the status of tee."""
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        step = data['steps'][0]
        step['verify'], step['effects']['writes'] = [['exit0', 'npm', 'test']], ['app.js', 'app.test.js', 'test.log']
        step['test_first'] = {'command': ['npm', 'test'], 'test_paths': ['app.test.js']}
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        (self.work / 'package.json').write_text('{"scripts": {"test": "node --test app.test.js | tee test.log"}}', encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'package')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        (self.work / 'app.test.js').write_text("require('node:test').test('one', () => { require('node:assert').equal(require('./app'), 1) })\n", encoding='utf-8')
        (self.work / 'app.js').write_text('module.exports = 2\n', encoding='utf-8')
        self.ok('test-first-note', '--step', 'fix', '--reason', 'The script hides the status')
        result = self.call('verify', '--step', 'fix')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('its own summary counts 1 failed', result.stdout)


class ManyEmptyLines(unittest.TestCase):
    def test_empty_lines_do_not_stall_the_search(self):
        """Each line start searched all empty lines after it: 100,000 of them took minutes, after the check and its time limit."""
        import time
        from mission_control.panel_rounds import named_work
        from mission_control.request_text import DRAFT_LINE
        text, before = '\n' * 200_000, time.process_time()
        for argv in (('go', 'test', '-v'), ('mvn', 'test'), ('npm', 'test'), ('cargo', 'nextest', 'run'), ('node', '--test'), ('pytest',)):
            self.assertEqual(counted(text, *argv)['tier'], 'unknown')
        named_work('skeptic-record', text)
        DRAFT_LINE.findall(text)
        self.assertLess(time.process_time() - before, 10)


class DetachedProcess(unittest.TestCase):
    def test_a_process_that_keeps_the_output_open_hides_no_result(self):
        from mission_control.checks import run_captured
        script = ('import subprocess, sys; subprocess.Popen([sys.executable, "-c", "import time; time.sleep(7)"], start_new_session=True); '
                  'print("1 passed in 0.01s")')
        metadata = {}
        status, output = run_captured([sys.executable, '-c', script], None, 30, metadata=metadata)
        self.assertEqual((status, output), (0, '1 passed in 0.01s\n'))
        self.assertEqual(metadata, {})


class Shortfall(unittest.TestCase):
    def test_only_a_project_script_can_hide_failures(self):
        self.assertIsNone(shortfall(counted('--- PASS: A (0.00s)\n--- FAIL: B (0.00s)\n', 'go', 'test', '-v')))
        self.assertIsNotNone(shortfall(counted('# pass 1\n# fail 1\n', 'npm', 'test')))


if __name__ == '__main__':
    unittest.main()
