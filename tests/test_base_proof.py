"""prove: the step's tests fail without its implementation, shown in a temporary copy; the workspace never changes."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_test_first import TestFirstBase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from mission_control import base_copy, base_proof  # noqa: E402

UNRELATED = "import app\nassert app.VALUE in (1, 2), 'wrong value'\n"


class ProveBase(TestFirstBase):
    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temporary = Path(temporary.name)
        environment = patch.dict(os.environ, {'TMPDIR': str(self.temporary)})
        environment.start()
        self.addCleanup(environment.stop)

    def begin_in_repo(self, committed=True):
        self.init_repo()
        if committed:
            self.write('app.py', 'VALUE = 1\n')
            self.git('add', 'app.py')
            self.git('commit', '-q', '-m', 'app')
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)

    def prove(self, code=0):
        result = self.call('prove', '--step', 'one')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(list(self.temporary.iterdir()), [], 'the temporary copy is removed')
        return json.loads(result.stdout.strip().splitlines()[-1])

    def next_action(self):
        return json.loads(self.call('status').stdout)['next_action']


class ProveConfirms(ProveBase):
    def test_implementation_first_then_prove_confirms_against_the_base(self):
        self.begin_in_repo()
        self.implement()
        self.write_test()
        self.assertEqual(self.call('red', '--step', 'one').returncode, 2)
        self.assertEqual(self.next_action()['action'], 'prove')
        status_before = self.git('status', '--porcelain')
        self.assertEqual(self.prove()['result'], 'red_against_base')
        self.assertEqual((self.root / 'app.py').read_text(), 'VALUE = 2\n')
        self.assertEqual(self.git('status', '--porcelain'), status_before)
        self.assertEqual(self.next_action()['action'], 'verify')
        result = self.call('verify', '--step', 'one')
        self.assertEqual(result.returncode, 0, result.stderr)
        outcome = self.entry()['discipline_outcome']
        self.assertEqual(outcome['red_green'], 'confirmed_against_base')
        self.assertEqual(outcome['base_proof'], 'red_against_base')

    def test_a_file_new_since_the_base_is_removed_in_the_copy(self):
        del self.step['test_first']['failure_matches']
        self.begin_in_repo(committed=False)
        self.implement()
        self.write_test()
        self.assertEqual(self.prove()['result'], 'red_against_base')
        self.assertTrue((self.root / 'app.py').exists())

    def test_a_different_failure_than_failure_matches_is_inconclusive(self):
        self.begin_in_repo(committed=False)
        self.implement()
        self.write_test()
        proof = self.prove(1)
        self.assertEqual(proof['result'], 'inconclusive')
        self.assertIn('failure_matches', proof['reason'])

    def test_tests_inside_a_reverted_directory_are_kept_current(self):
        command = ['python3', '-B', 'src/check_app.py']
        self.step['effects']['writes'] = ['src', 'src/check_app.py']
        self.step['test_first'] = dict(self.step['test_first'], command=command, test_paths=['src/check_app.py'])
        self.step['verify'] = [['exit0', *command]]
        self.init_repo()
        self.write('src/app.py', 'VALUE = 1\n')
        self.git('add', 'src')
        self.git('commit', '-q', '-m', 'src')
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.write('src/app.py', 'VALUE = 2\n')
        self.write('src/check_app.py', "import app\nassert app.VALUE == 2, 'wrong value'\n")
        self.assertEqual(self.prove()['result'], 'red_against_base')


class ProveDoesNotConfirm(ProveBase):
    def test_tests_that_pass_without_the_implementation_are_not_red(self):
        self.begin_in_repo()
        self.implement()
        self.write_test(UNRELATED)
        proof = self.prove(1)
        self.assertEqual(proof['result'], 'not_red')
        self.assertEqual(self.next_action()['action'], 'test_first_note')
        refused = self.call('verify', '--step', 'one')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('prove found not_red', refused.stderr)
        self.assertEqual(self.call('test-first-note', '--step', 'one', '--reason', 'kept as a smoke test').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        outcome = self.entry()['discipline_outcome']
        self.assertEqual((outcome['red_green'], outcome['base_proof']), ('unconfirmed', 'not_red'))
        self.assertEqual(self.review().returncode, 0)
        finished = self.call('finish')
        self.assertIn('also passed without the implementation', finished.stdout)

    def test_a_test_that_needs_an_ignored_file_is_inconclusive_not_red(self):
        self.begin_in_repo()
        with (self.root / '.gitignore').open('a', encoding='utf-8') as ignore:
            ignore.write('local.cfg\n')
        self.write('local.cfg', 'x\n')
        self.implement()
        self.write_test("import app, pathlib\nassert pathlib.Path('local.cfg').exists()\nassert app.VALUE == 2, 'wrong value'\n")
        proof = self.prove(1)
        self.assertEqual(proof['result'], 'inconclusive')
        self.assertIn('ignored files', proof['reason'])

    def test_a_run_without_the_implementation_that_hangs_is_inconclusive(self):
        self.step['verify_timeout'] = 2
        del self.step['test_first']['failure_matches']
        self.begin_in_repo()
        self.implement()
        self.write_test('import app\nwhile app.VALUE != 2:\n    pass\n')
        proof = self.prove(1)
        self.assertEqual(proof['result'], 'inconclusive')
        self.assertIn('timed out', proof['reason'])

    def test_a_proof_made_stale_by_a_test_change_does_not_count(self):
        self.begin_in_repo()
        self.implement()
        self.write_test()
        self.assertEqual(self.prove()['result'], 'red_against_base')
        self.write_test(PASSING_CHANGED)
        self.assertEqual(self.next_action()['action'], 'prove')
        refused = self.call('verify', '--step', 'one')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('run prove', refused.stderr)

    def test_a_test_changed_after_red_before_any_work_asks_for_red_again(self):
        self.begin_in_repo()
        self.write_test()
        self.assertEqual(self.call('red', '--step', 'one').returncode, 0)
        self.write_test(PASSING_CHANGED)
        self.assertEqual(self.next_action()['action'], 'red')

    def test_unreadable_test_paths_after_a_note_lead_to_verify_not_a_prove_loop(self):
        self.step['effects']['writes'] = ['app.py', 'tests']
        self.step['test_first']['test_paths'] = ['tests']
        self.begin_in_repo()
        (self.root / 'tests').mkdir()
        self.implement()
        self.assertEqual(self.call('test-first-note', '--step', 'one', '--reason', 'a directory of tests').returncode, 0)
        self.assertEqual(self.next_action()['action'], 'verify')

    def test_right_after_red_implementing_comes_first(self):
        self.begin_in_repo()
        self.write_test()
        self.assertEqual(self.call('red', '--step', 'one').returncode, 0)
        self.assertEqual(self.next_action()['action'], 'verify')

    def test_prove_needs_the_active_step(self):
        self.init_repo()
        self.write('app.py', 'VALUE = 1\n')
        self.init()
        refused = self.call('prove', '--step', 'one')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('active step', refused.stderr)


PASSING_CHANGED = "import app\nassert app.VALUE == 2, 'wrong value: ' + str(app.VALUE)\n"


class CopyRules(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.top = self.base / 'repo'
        self.top.mkdir()
        import subprocess
        self.run_git = lambda *args: subprocess.run(['git', '-C', str(self.top), '-c', 'user.name=t', '-c',
                                                     'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', *args],
                                                    check=True, capture_output=True)
        self.run_git('init', '-q')

    def copy(self, skip=None):
        destination = self.base / 'copy'
        destination.mkdir()
        budget = base_copy.Budget()
        base_copy.copy_repository(self.top, destination, skip, budget)
        return destination, budget

    def test_links_are_copied_as_links_and_never_read_through(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'f.txt').write_text('SECRET\n', encoding='utf-8')
        (self.top / 'd').mkdir()
        (self.top / 'd/f.txt').write_text('tracked\n', encoding='utf-8')
        self.run_git('add', '.')
        self.run_git('commit', '-q', '-m', 'd')
        (self.top / 'd/f.txt').unlink()
        (self.top / 'd').rmdir()
        os.symlink(outside, self.top / 'd')
        os.symlink(outside, self.top / 'link')
        destination, _ = self.copy()
        self.assertTrue((destination / 'd').is_symlink())
        self.assertTrue((destination / 'link').is_symlink())
        self.assertEqual((outside / 'f.txt').read_text(), 'SECRET\n')

    def test_put_back_never_writes_through_a_link_in_the_copy(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'f.py').write_text('KEEP\n', encoding='utf-8')
        destination = self.base / 'copy'
        destination.mkdir()
        os.symlink(outside, destination / 'd')
        with self.assertRaises(base_copy.Unavailable):
            base_copy.put_back(self.top, destination, {'status': 'empty'}, ['d/f.py'], base_copy.Budget())
        self.assertEqual((outside / 'f.py').read_text(), 'KEEP\n')

    def test_the_mission_directory_and_ignored_files_are_left_out(self):
        (self.top / '.gitignore').write_text('build/\n', encoding='utf-8')
        for name in ('.mission/state.json', 'build/out.bin', 'src/a.py'):
            (self.top / name).parent.mkdir(parents=True, exist_ok=True)
            (self.top / name).write_text('x\n', encoding='utf-8')
        destination, budget = self.copy(skip='.mission')
        self.assertTrue((destination / 'src/a.py').exists())
        self.assertFalse((destination / '.mission').exists())
        self.assertFalse((destination / 'build').exists())
        self.assertEqual(budget.files, 2)

    def test_a_repository_over_the_limit_is_unavailable(self):
        for index in range(3):
            (self.top / ('f' + str(index))).write_text('x', encoding='utf-8')
        with patch.object(base_copy, 'MAX_COPY_FILES', 2):
            with self.assertRaises(base_copy.Unavailable):
                self.copy()

    def test_put_back_restores_modes_and_removes_new_files(self):
        (self.top / 'tool.sh').write_text('#!/bin/sh\n', encoding='utf-8')
        (self.top / 'tool.sh').chmod(0o755)
        self.run_git('add', '.')
        self.run_git('commit', '-q', '-m', 'tool')
        head = self.run_git('rev-parse', 'HEAD').stdout.decode().strip()
        destination = self.base / 'copy'
        (destination / 'pkg').mkdir(parents=True)
        (destination / 'tool.sh').write_text('changed\n', encoding='utf-8')
        (destination / 'pkg/new.py').write_text('new\n', encoding='utf-8')
        base_copy.put_back(self.top, destination, {'status': 'commit', 'commit': head}, ['tool.sh', 'pkg'], base_copy.Budget())
        self.assertEqual((destination / 'tool.sh').read_text(), '#!/bin/sh\n')
        self.assertEqual((destination / 'tool.sh').stat().st_mode & 0o777, 0o755)
        self.assertFalse((destination / 'pkg').exists())


class Judging(unittest.TestCase):
    def run_of(self, status, tier='assertions_executed', **extra):
        return dict({'exit_status': status, 'grade': {'tier': tier}}, **extra)

    def test_only_a_passing_control_and_a_failing_run_prove(self):
        judge = base_proof.judge
        self.assertEqual(judge(self.run_of(0), self.run_of(1), True)[0], 'red_against_base')
        self.assertEqual(judge(self.run_of(1), self.run_of(1), True)[0], 'inconclusive')
        self.assertEqual(judge(self.run_of(0, 'build_only'), self.run_of(1), True)[0], 'inconclusive')
        self.assertEqual(judge(self.run_of(0), self.run_of(0), True)[0], 'not_red')
        self.assertEqual(judge(self.run_of(0), self.run_of(0, 'build_only'), True)[0], 'inconclusive')
        self.assertEqual(judge(self.run_of(0, 'unknown'), self.run_of(0, 'unknown'), False)[0], 'not_red')
        self.assertEqual(judge(self.run_of(0), self.run_of(None, error='timed out'), True)[0], 'inconclusive')


if __name__ == '__main__':
    unittest.main()
