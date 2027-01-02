"""Changes inside a submodule or a nested repository are seen, and a sparse checkout is not a difference."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_draft_in_mission import DRAFT, DraftFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import scope_check  # noqa: E402
from mission_control.workspace_identity import Observation, commit_tree, measure  # noqa: E402

GIT = ('git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'protocol.file.allow=always')


def git(where, *args):
    return subprocess.run([*GIT, '-C', str(where), *args], check=True, capture_output=True, text=True).stdout.strip()


def repository(path, **files):
    path.mkdir(parents=True)
    git(path, 'init', '-q')
    for name, text in files.items():
        (path / (name + '.py')).write_text(text, encoding='utf-8')
    git(path, 'add', '.')
    git(path, 'commit', '-q', '-m', 'base')
    return path


class Scope(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.top = Path(temporary.name).resolve()
        self.work = repository(self.top / 'work', app='a\n')

    def changed(self, before, *declared):
        result = scope_check.compare(before, self.now(), declared, self.work, None)
        self.assertEqual(result['status'], 'performed')
        return [item['path'] for item in result['observed']]

    def now(self):
        return scope_check.snapshot(self.work, None)

    def submodule(self):
        repository(self.top / 'lib', lib='one\n')
        git(self.work, 'submodule', 'add', '-q', str(self.top / 'lib'), 'vendor')
        git(self.work, 'commit', '-q', '-m', 'vendor')

    def test_an_edit_inside_a_submodule_is_seen_by_its_file_name(self):
        self.submodule()
        before = self.now()
        self.assertEqual(before['paths'], {})
        (self.work / 'vendor/lib.py').write_text('two\n', encoding='utf-8')
        (self.work / 'vendor/new.py').write_text('x\n', encoding='utf-8')
        self.assertEqual(self.changed(before), ['vendor/lib.py', 'vendor/new.py'])
        self.assertEqual(self.changed(before, 'vendor/lib.py'), ['vendor/new.py'])
        self.assertEqual(self.changed(before, 'vendor'), [])

    def test_a_submodule_that_was_dirty_before_is_compared_by_content(self):
        self.submodule()
        (self.work / 'vendor/lib.py').write_text('dirty\n', encoding='utf-8')
        before = self.now()
        self.assertEqual(self.changed(before), [])
        (self.work / 'vendor/lib.py').write_text('dirtier\n', encoding='utf-8')
        self.assertEqual(self.changed(before), ['vendor/lib.py'])

    def test_another_submodule_commit_is_a_change_of_the_submodule(self):
        self.submodule()
        before = self.now()
        (self.work / 'vendor/lib.py').write_text('two\n', encoding='utf-8')
        git(self.work / 'vendor', 'commit', '-q', '-a', '-m', 'two')
        self.assertEqual(self.changed(before), ['vendor'])

    def test_a_declared_write_in_a_nested_repository_is_declared(self):
        nested = repository(self.work / 'nested', app='a\n', other='a\n')
        before = self.now()
        self.assertEqual(list(before['paths']), ['nested/'])
        (nested / 'app.py').write_text('b\n', encoding='utf-8')
        git(nested, 'status')
        self.assertEqual(self.changed(before, 'nested/app.py'), [])
        (nested / 'other.py').write_text('b\n', encoding='utf-8')
        self.assertEqual(self.changed(before, 'nested/app.py'), ['nested/other.py'])

    def test_a_workspace_below_the_top_keeps_its_own_names(self):
        (self.work / 'sub').mkdir()
        repository(self.work / 'sub/nested', app='a\n')
        (self.work / 'app.py').write_text('b\n', encoding='utf-8')
        self.assertEqual(list(scope_check.snapshot(self.work / 'sub', None)['paths']), ['nested/'])

    def test_too_many_changes_in_a_nested_repository_are_not_called_clean(self):
        nested = repository(self.work / 'nested', app='a\n')
        for number in range(1001):
            (nested / (str(number) + '.txt')).touch()
        self.assertEqual(self.now()['status'], 'unavailable')

    def test_a_file_left_out_by_a_sparse_checkout_counts_as_committed(self):
        for name in ('in', 'out'):
            (self.work / name).mkdir()
            (self.work / name / 'f.txt').write_text(name, encoding='utf-8')
        git(self.work, 'add', '.')
        git(self.work, 'commit', '-q', '-m', 'two')
        git(self.work, 'sparse-checkout', 'set', 'in')
        self.assertFalse((self.work / 'out').exists())
        step = {'effects': {'writes': ['in/f.txt'], 'reads': []}, 'verify': []}
        tree = measure(Observation(str(self.work), None), step)['tree']
        self.assertEqual(tree, commit_tree(self.work, 'HEAD', ''))
        (self.work / 'app.py').unlink()
        self.assertNotEqual(measure(Observation(str(self.work), None), step)['tree'], tree)


class RedInsideADeclaredDirectory(DraftFixture):
    def test_a_new_test_is_not_a_change_of_the_implementation(self):
        """gate asks to declare the files of a declared directory too, and then red refused the test written there."""
        self.repository()
        (self.work / 'pkg').mkdir()
        (self.work / 'pkg/app.py').write_text('def value():\n    return 1\n', encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'package')
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        step = data['steps'][0]
        command = ['python3', '-B', '-m', 'unittest', 'discover', '-s', 'pkg']
        step['verify'], step['effects']['writes'] = [['exit0', *command]], ['pkg', 'pkg/app.py', 'pkg/test_app.py']
        step['test_first'] = {'command': command, 'test_paths': ['pkg/test_app.py']}
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        test = 'import unittest\nfrom app import value\n\n\nclass T(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(value(), 2)\n'
        (self.work / 'pkg/test_app.py').write_text(test, encoding='utf-8')
        self.ok('red', '--step', 'fix')
        (self.work / 'pkg/app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.ok('verify', '--step', 'fix')
        self.assertEqual(json.loads(self.ok('status').stdout)['steps']['fix']['discipline_outcome']['red_green'], 'confirmed')


if __name__ == '__main__':
    unittest.main()
