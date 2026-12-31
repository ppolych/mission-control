"""Census of every place the controller starts a process, and of every git command it runs.

The controller reads untrusted workspaces. Repository configuration can name commands that git runs: textconv and
external diff drivers, filters, hooks and fsmonitor. Only two modules may start a process, and every git call goes
through git_read.run_git with a known subcommand. A new call site fails here until it is reviewed and listed.
"""
import ast
from pathlib import Path
import unittest

PACKAGE = Path(__file__).resolve().parents[1] / 'scripts/mission_control'
SPAWNERS = {'subprocess': {'run', 'Popen', 'call', 'check_call', 'check_output', 'getoutput', 'getstatusoutput'},
            'os': {'system', 'popen', 'execv', 'execve', 'execvp', 'execvpe', 'execl', 'execle', 'execlp', 'execlpe',
                   'spawnv', 'spawnve', 'spawnvp', 'spawnvpe', 'spawnl', 'spawnle', 'spawnlp', 'spawnlpe', 'posix_spawn',
                   'posix_spawnp', 'fork', 'forkpty'},
            'pty': {'spawn', 'fork'}, 'asyncio': {'create_subprocess_exec', 'create_subprocess_shell'}}
# Modules whose import alone means another way to start processes or to reach the spawners indirectly.
FORBIDDEN_IMPORTS = {'multiprocessing', 'concurrent.futures.process', 'importlib'}
# module -> the spawning references it may make, how many, and why.
ALLOWED_SPAWNS = {
    ('loader.py', 'import importlib.machinery'): 1,  # gives the ordinary source loader this package's own files, read once
    ('git_read.py', 'subprocess.run'): 1,  # read-only git with a scrubbed environment, fsmonitor and filters off, no stdin
    ('processes.py', 'subprocess.Popen'): 1,  # declared check commands in their own process group, killed afterwards
}
# git subcommands the controller runs; none of them runs a configured command with the arguments used.
GIT_SUBCOMMANDS = {'rev-parse', 'ls-files', 'ls-tree', 'cat-file', 'status', 'diff', 'check-ignore', 'for-each-ref',
                   'hash-object', 'merge-base', 'check-attr', 'config'}  # check-attr and config --get only read


def modules():
    for path in sorted(PACKAGE.glob('*.py')):
        yield path.name, ast.parse(path.read_text(encoding='utf-8'))


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return '.'.join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else None


def spawning_calls(tree):
    """Every reference to a spawning function, called or not, through any alias; and every indirect route."""
    modules_as, names_as = {}, {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules_as[alias.asname or alias.name.split('.')[0]] = alias.name if alias.asname else alias.name.split('.')[0]
                if alias.name in FORBIDDEN_IMPORTS or alias.name.split('.')[0] in FORBIDDEN_IMPORTS:
                    yield 'import ' + alias.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module in FORBIDDEN_IMPORTS or node.module.split('.')[0] in FORBIDDEN_IMPORTS:
                yield 'import ' + node.module
            for alias in node.names:
                if alias.name == '*' and node.module in SPAWNERS:
                    yield 'from ' + node.module + ' import *'
                elif alias.name in SPAWNERS.get(node.module, ()):
                    names_as[alias.asname or alias.name] = node.module + '.' + alias.name
                elif node.module == 'os' or alias.name in SPAWNERS:
                    modules_as[alias.asname or alias.name] = alias.name if alias.name in SPAWNERS else node.module
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            path = dotted(node)
            if path:
                head, _, rest = path.partition('.')
                path = modules_as.get(head, head) + ('.' + rest if rest else '')
                module, _, function = path.rpartition('.')
                if function in SPAWNERS.get(module.rpartition('.')[2], ()):
                    yield module.rpartition('.')[2] + '.' + function
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names_as:
            yield names_as[node.id]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ('getattr', '__import__', 'eval', 'exec'):
            target = node.args[0] if node.args else None
            if node.func.id != 'getattr' or (isinstance(target, ast.Name) and modules_as.get(target.id, target.id) in SPAWNERS):
                yield node.func.id


def git_calls(tree):
    """The literal arguments after the workspace of each run_git call."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            function = node.func
            name = function.attr if isinstance(function, ast.Attribute) else getattr(function, 'id', None)
            if name == 'run_git':
                yield [arg.value for arg in node.args[1:] if isinstance(arg, ast.Constant)], node.args[1:]


class ProcessCensus(unittest.TestCase):
    def test_only_the_listed_modules_start_processes(self):
        from collections import Counter
        found = Counter((name, call) for name, tree in modules() for call in spawning_calls(tree))
        self.assertEqual(dict(found), ALLOWED_SPAWNS)

    def test_checks_never_start_git_directly(self):
        for name, tree in modules():
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, 'id', getattr(node.func, 'attr', None)) == 'supervised_process':
                    first = node.args[0] if node.args else None
                    if isinstance(first, ast.List) and first.elts and isinstance(first.elts[0], ast.Constant):
                        self.assertNotEqual(first.elts[0].value, 'git', name)

    def test_every_git_call_names_a_known_subcommand_first(self):
        for name, tree in modules():
            for literals, args in git_calls(tree):
                if name == 'git_read.py' and not args:
                    continue
                with self.subTest(module=name, args=literals):
                    self.assertTrue(args and isinstance(args[0], ast.Constant), 'the subcommand must be a literal')
                    self.assertIn(args[0].value, GIT_SUBCOMMANDS)

    def test_diffs_never_run_a_configured_diff_command(self):
        for name, tree in modules():
            for literals, _ in git_calls(tree):
                if literals[:1] != ['diff']:
                    continue
                with self.subTest(module=name, args=literals):
                    self.assertIn('--no-ext-diff', literals)
                    self.assertTrue('--no-textconv' in literals or '--name-only' in literals,
                                    'a diff that prints content needs --no-textconv')

    def test_config_only_reads(self):
        for name, tree in modules():
            for literals, _ in git_calls(tree):
                if literals[:1] == ['config']:
                    with self.subTest(module=name, args=literals):
                        self.assertIn(literals[1], ('--get', '-z', '--get-regexp'))

    def test_blobs_are_read_raw(self):
        for name, tree in modules():
            for literals, _ in git_calls(tree):
                if literals[:1] == ['cat-file']:
                    with self.subTest(module=name, args=literals):
                        self.assertFalse({'--textconv', '--filters', '--batch-command'} & set(literals))

    def test_the_census_notices_a_new_spawn_in_any_form(self):
        forms = {
            'import subprocess\nsubprocess.check_output(["x"])': 'subprocess.check_output',
            'from os import system\nsystem("x")': 'os.system',
            'import subprocess as sp\nsp.run(["x"])': 'subprocess.run',
            'import os as o\no.system("x")': 'os.system',
            'from subprocess import *\nrun(["x"])': 'from subprocess import *',
            'import subprocess\ngetattr(subprocess, "run")(["x"])': 'getattr',
            'import subprocess\nf = subprocess.Popen': 'subprocess.Popen',
            '__import__("subprocess").run(["x"])': '__import__',
            'from . import processes\nprocesses.subprocess.run(["x"])': 'subprocess.run',
            'import os\nos.spawnlp(0, "x", "x")': 'os.spawnlp',
            'import multiprocessing': 'import multiprocessing',
            'from importlib import import_module': 'import importlib',
        }
        for source, expected in forms.items():
            with self.subTest(source=source):
                self.assertIn(expected, list(spawning_calls(ast.parse(source))))


if __name__ == '__main__':
    unittest.main()
