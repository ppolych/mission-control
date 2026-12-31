"""Grade a finished workspace with tests that the agent never had."""
import ast
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

import sandbox

TASKS = Path(__file__).resolve().with_name('tasks')
IGNORED = shutil.ignore_patterns('.git', '.mission*', '__pycache__', '*.pyc')
SECONDS = 120
# Each result is written when it is known, so a test that hangs costs only itself and those after it.
HARNESS = """
import sys, unittest
where, root, log = sys.argv[1:]
sys.path[:0] = [root]
class Result(unittest.TestResult):
    def stopTest(self, test):
        bad = any(test is item[0] or getattr(item[0], 'test_case', None) is test for item in self.failures + self.errors + self.skipped)
        with open(log, 'a') as file:
            file.write(('fail ' if bad else 'pass ') + test.id().split('.')[-1] + chr(10))
        super().stopTest(test)
unittest.defaultTestLoader.discover(where, top_level_dir=root if where.startswith(root) else where).run(Result())
"""


def task_names():
    return sorted(path.name for path in TASKS.iterdir() if (path / 'request.md').is_file())


def expected(directory):
    """Test names from the source, so that a test that does not run is a failure and not a smaller total."""
    found = []
    for path in sorted(Path(directory).rglob('test_*.py')):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
                found.append(node.name)
    if len(found) != len(set(found)):
        raise ValueError('Test names must be unique in ' + str(directory))
    return found


def execute(tree, tests, isolated):
    """Names of the tests that passed."""
    with tempfile.TemporaryDirectory() as directory:
        log = Path(directory) / 'log'
        log.touch()
        inside = tests.is_relative_to(tree)
        if isolated:
            where = sandbox.WORKSPACE + '/' + str(tests.relative_to(tree)) if inside else '/opt/checks'
            command = sandbox.base(tree, network=False)
            command += [] if inside else ['--ro-bind', str(tests), '/opt/checks']
            command += ['--bind', directory, '/opt/log', '--setenv', 'PATH', '/usr/bin:/bin', '--', '/usr/bin/python3', '-B', '-c', HARNESS,
                        where, sandbox.WORKSPACE, '/opt/log/log']
        else:
            command = [sys.executable, '-B', '-c', HARNESS, str(tests), str(tree), str(log)]
        command, options = sandbox.start(command)
        try:
            subprocess.run(command, cwd=tree, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=SECONDS, **options)
        except subprocess.TimeoutExpired:
            pass
        finally:
            sandbox.finish(options)
        rows = [line.split() for line in log.read_text(encoding='utf-8').splitlines()]
        return {name for result, name in rows if result == 'pass'} - {name for result, name in rows if result == 'fail'}


def uncopied(directory, names):
    """Besides the ignored names: pipes, sockets and what cannot be read. A test that needs one fails, and nothing crashes."""
    skipped = set(IGNORED(directory, names))
    for name in set(names) - skipped:
        path = os.path.join(directory, name)
        mode = os.lstat(path).st_mode
        if not stat.S_ISLNK(mode) and not (stat.S_ISREG(mode) and os.access(path, os.R_OK)
                                           or stat.S_ISDIR(mode) and os.access(path, os.R_OK | os.X_OK)):
            skipped.add(name)
    return skipped


def copy_delivery(workspace, tree):
    """A copy whose directories can be changed, whatever modes the agent left."""
    shutil.copytree(workspace, tree, ignore=uncopied, symlinks=True)
    for directory, _, _ in os.walk(tree):
        os.chmod(directory, 0o700)
    tests = tree / 'tests'
    if tests.is_symlink() or tests.is_file():
        tests.unlink()


def grade(task, workspace, isolated=True):
    """Hidden and original public tests on a copy of the workspace, with the original public tests put back."""
    source = TASKS / task
    with tempfile.TemporaryDirectory() as directory:
        tree = Path(directory).resolve() / 'app'
        copy_delivery(workspace, tree)
        changed = [str(path.relative_to(source / 'base')) for path in sorted((source / 'base/tests').rglob('*.py'))
                   if not (tree / path.relative_to(source / 'base')).is_file()
                   or (tree / path.relative_to(source / 'base')).read_bytes() != path.read_bytes()]
        shutil.rmtree(tree / 'tests', ignore_errors=True)
        shutil.copytree(source / 'base/tests', tree / 'tests', ignore=IGNORED)
        results = {}
        for kind, tests in (('hidden', source / 'hidden'), ('public', tree / 'tests')):
            wanted = expected(tests)
            passed = execute(tree, tests, isolated)
            results[kind] = {'total': len(wanted), 'failed': [name for name in wanted if name not in passed]}
    return dict(results, correct=not results['hidden']['failed'] and not results['public']['failed'], public_tests_changed=changed)


def variant(task, kind, directory):
    """The starting files of a task, or one of its two worked answers on top of them."""
    target = Path(directory) / (task + '-' + kind)
    shutil.copytree(TASKS / task / 'base', target, ignore=IGNORED)
    if kind != 'base':
        shutil.copytree(TASKS / task / kind, target, ignore=IGNORED, dirs_exist_ok=True)
    return target
