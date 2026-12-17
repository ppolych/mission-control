"""Regressions from the second review of prove: each test names the defect it pins."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_base_proof import ProveBase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from mission_control import base_copy, base_proof, observations  # noqa: E402
from mission_control.test_first import test_first_advice  # noqa: E402

CHECK = "import app\nassert app.VALUE == 2, 'wrong value'\n"


class FreshCopies(ProveBase):
    def test_bytecode_from_the_control_or_the_workspace_never_stands_in_for_the_base(self):
        command = ['python3', 'check_app.py']
        self.step['test_first']['command'] = command
        self.step['verify'] = [['exit0', *command]]
        self.begin_in_repo()
        self.implement()
        self.write_test(CHECK)
        # Bytecode of the current app.py in the workspace, as a run there leaves it. Unchecked-hash bytecode is never
        # compared with its source, so a copy that carried it would load the current implementation, whatever app.py says.
        compile_unchecked = ('import py_compile; py_compile.compile("app.py", '
                             'invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)')
        subprocess.run(['python3', '-c', compile_unchecked], cwd=self.root, check=True)
        self.assertTrue(any((self.root / '__pycache__').iterdir()))
        self.assertEqual(self.prove()['result'], 'red_against_base')


class PythonLeaks(ProveBase):
    def test_a_path_file_naming_the_workspace_makes_not_red_inconclusive(self):
        environment = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(['rm', '-rf', str(environment)]))
        subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(environment)], check=True)
        site = next(environment.glob('lib/python*/site-packages'))
        (site / 'workspace.pth').write_text(str(self.root / 'src') + '\n', encoding='utf-8')
        command = [str(environment / 'bin/python'), '-B', 'check_app.py']
        self.step['effects']['writes'] = ['src/app.py', 'check_app.py']
        self.step['test_first']['command'] = command
        self.step['verify'] = [['exit0', *command]]
        self.init_repo()
        self.write('src/app.py', 'VALUE = 1\n')
        self.git('add', 'src')
        self.git('commit', '-q', '-m', 'src')
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.write('src/app.py', 'VALUE = 2\n')
        self.write_test(CHECK)
        proof = self.prove(1)
        self.assertEqual(proof['result'], 'inconclusive')
        self.assertIn('workspace.pth', proof['reason'])


class Advice(ProveBase):
    def test_a_prove_before_any_work_still_leads_to_red(self):
        self.begin_in_repo()
        self.write_test()
        self.prove(1)
        self.assertEqual(self.next_action()['action'], 'red')
        self.assertEqual(self.call('red', '--step', 'one').returncode, 0)

    def test_an_unobservable_implementation_never_loops_on_prove(self):
        contract = {'discipline': 'strict'}
        step = {'test_first': {'test_paths': ['t.py']}, 'effects': {'writes': ['big', 't.py']}}
        unavailable = {'big': {'status': 'unavailable', 'reason': 'directory_too_large'}}
        with patch.object(observations, 'artifact_observations', return_value=unavailable):
            self.assertIsNone(test_first_advice(contract, step, {'test_first_notes': [{'reason': 'x'}]}, '/workspace'))
            self.assertIsNone(test_first_advice(contract, step, {}, '/workspace'))


class CopyRules(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.top = Path(temporary.name).resolve() / 'repo'
        self.top.mkdir()
        self.git('init', '-q')

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.top), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
                               '-c', 'commit.gpgsign=false', *args], check=True, capture_output=True, text=True).stdout.strip()

    def test_a_path_inside_a_submodule_at_the_base_is_refused(self):
        self.git('commit', '-q', '--allow-empty', '-m', 'one')
        head = self.git('rev-parse', 'HEAD')
        self.git('update-index', '--add', '--cacheinfo', '160000,' + head + ',lib')
        self.git('commit', '-q', '-m', 'submodule')
        commit = self.git('rev-parse', 'HEAD')
        for name in ('lib/util.py', 'lib'):
            with self.subTest(name=name), self.assertRaises(base_copy.Unavailable):
                base_copy.base_entries(self.top, commit, name)

    def test_a_path_git_converts_on_checkout_is_refused(self):
        (self.top / '.gitattributes').write_text('expected.txt text eol=crlf\nplain.txt -text\n', encoding='utf-8')
        for name in ('expected.txt', 'plain.txt'):
            (self.top / name).write_text('x\n', encoding='utf-8')
        with self.assertRaises(base_copy.Unavailable):
            base_copy.refuse_conversions(self.top, ['expected.txt'])
        base_copy.refuse_conversions(self.top, ['plain.txt'])

    def test_put_back_refuses_a_base_file_git_would_convert(self):
        (self.top / '.gitattributes').write_text('expected.txt text eol=crlf\n', encoding='utf-8')
        (self.top / 'expected.txt').write_text('x\n', encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'crlf')
        copy = self.top.parent / 'copy'
        copy.mkdir()
        (copy / 'expected.txt').write_text('changed\n', encoding='utf-8')
        base = {'status': 'commit', 'commit': self.git('rev-parse', 'HEAD')}
        with self.assertRaises(base_copy.Unavailable):
            base_copy.put_back(self.top, copy, base, ['expected.txt'], base_copy.Budget())
        self.assertEqual((copy / 'expected.txt').read_text(), 'changed\n', 'nothing is removed before the refusal')

    def test_a_copy_replaced_by_a_link_is_never_written_through(self):
        outside = self.top.parent / 'outside'
        outside.mkdir()
        link = self.top.parent / 'copy'
        os.symlink(outside, link)
        with self.assertRaises(base_copy.Unavailable):
            base_copy.writable_target(link, 'app.py')

    def test_arguments_name_the_workspace_by_component(self):
        places = {'/x/proj'}
        self.assertFalse(base_proof.argument_names_a_place('/x/proj-venv/bin/python', places))
        self.assertTrue(base_proof.argument_names_a_place('/x/proj/check.py', places))
        self.assertTrue(base_proof.argument_names_a_place('--rootdir=/x/proj', places))


if __name__ == '__main__':
    unittest.main()
