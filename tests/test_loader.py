"""An installation on a slow file system reads its sources together and behaves like any other."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from mission_control import loader  # noqa: E402

MOUNTS = r"""22 1 8:32 / / rw,relatime - ext4 /dev/sdc rw
60 22 0:50 / /mnt/c rw,noatime - 9p C:\134 rw,aname=drvfs
61 60 8:33 / /mnt/c/linux rw,relatime shared:1 - ext4 /dev/sdd rw
62 22 0:51 / /mnt/my\040drive rw - fuse.sshfs host: rw
63 22 8:34 / /mnt/twice rw - 9p D: rw
64 22 8:34 / /mnt/twice rw - ext4 /dev/sde rw
"""
# Runs the real entrypoint as if the installation were on a slow mount, then reports what loaded each module.
DRIVER = """
import json, runpy, sys
sys.path.insert(0, sys.argv[1])
from mission_control import loader
sys.path.pop(0)
loader.on_slow_filesystem = lambda path: True
cli, sys.argv = sys.argv[1] + '/mission.py', ['mission.py', *sys.argv[2:]]
code = 0
try:
    runpy.run_path(cli, run_name='__main__')
except SystemExit as stop:
    code = stop.code
kinds = {name: type(module.__spec__.loader).__name__ for name, module in sys.modules.items() if name.startswith('mission_control.')}
read = any(getattr(finder, 'sources', None) for finder in sys.meta_path)
print(json.dumps({'code': code, 'kinds': kinds, 'read': read, 'threads': __import__('threading').active_count()}), file=sys.stderr)
"""


class MountTable(unittest.TestCase):
    def test_the_deepest_and_latest_mount_decides(self):
        for path, kind in (('/home/a', 'ext4'), ('/mnt/c', '9p'), ('/mnt/c/Users/a', '9p'), ('/mnt/cd/a', 'ext4'),
                           ('/mnt/c/linux/a', 'ext4'), ('/mnt/my drive/a', 'fuse.sshfs'), ('/mnt/twice/a', 'ext4')):
            self.assertEqual(loader.filesystem_type(path, MOUNTS), kind, path)

    def test_only_slow_types_change_how_modules_load(self):
        for kind, slow in (('9p', True), ('fuse.sshfs', True), ('ext4', False), (None, False)):
            with patch.object(loader, 'filesystem_type', return_value=kind), patch('builtins.open'):
                self.assertEqual(loader.on_slow_filesystem('/x'), slow, kind)
        with patch('builtins.open', side_effect=OSError):
            self.assertFalse(loader.on_slow_filesystem('/x'))

    def test_a_local_installation_keeps_ordinary_imports(self):
        before = list(sys.meta_path)
        with patch.object(loader, 'on_slow_filesystem', return_value=False):
            loader.install()
        self.assertEqual(sys.meta_path, before)


class ReadAll(unittest.TestCase):
    def test_order_is_kept_for_any_number_of_workers(self):
        for count in (0, 1, 5, 40):
            for workers in (1, 3, 16):
                self.assertEqual(loader.read_all(list(range(count)), lambda n: n * 2, workers), [n * 2 for n in range(count)])

    def test_the_first_failure_is_raised(self):
        def read(number):
            if number in (3, 7):
                raise ValueError(str(number))
            return number
        for workers in (1, 16):
            with self.assertRaisesRegex(ValueError, '^3$'):
                loader.read_all(list(range(10)), read, workers)

    def test_a_system_without_more_threads_still_reads_everything(self):
        with patch.object(threading.Thread, 'start', side_effect=RuntimeError("can't start new thread")):
            self.assertEqual(loader.read_all(list(range(40)), str, 16), [str(n) for n in range(40)])


class SlowInstallation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.scripts = self.root / 'skill/scripts'
        shutil.copytree(ROOT / 'scripts', self.scripts, ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copyfile(ROOT / 'VERSION', self.root / 'skill/VERSION')
        step = {'id': 's1', 'description': 'd', 'verify': [['exit0', 'true']], 'acceptance_refs': ['A'],
                'effects': {'reads': [], 'writes': [], 'network': 'none', 'external_actions': [], 'reversible': True}}
        (self.root / 'contract.json').write_text(json.dumps({
            'schema_version': 3, 'mission': 'probe', 'steps': [step], 'acceptance': [{'id': 'A', 'description': 'x'}]}))

    def ordinary(self, *args):
        return subprocess.run([sys.executable, str(self.scripts / 'mission.py'), *args], cwd=self.root, capture_output=True, text=True)

    def slow(self, *args):
        result = subprocess.run([sys.executable, '-c', DRIVER, str(self.scripts), *args], cwd=self.root, capture_output=True, text=True)
        *messages, report = result.stderr.strip().splitlines()
        return result.stdout, messages, json.loads(report)

    def test_it_runs_the_lifecycle_and_reports_the_same_identity(self):
        for command in (('init', '--contract', 'contract.json'), ('start', '--step', 's1'), ('verify', '--step', 's1')):
            _, messages, report = self.slow(*command)
            self.assertEqual(report['code'], 0, messages)
            self.assertEqual(report['threads'], 1)
        output, _, report = self.slow('handoff')
        self.assertEqual(report['kinds']['mission_control.reports'], 'HeldSource')
        self.assertTrue(report['read'])
        self.assertEqual(output, self.ordinary('handoff').stdout)
        self.assertEqual(json.loads(output)['installation']['cli'], str(self.scripts / 'mission.py'))

    def test_refusals_keep_their_exit_code_and_message(self):
        ordinary = self.ordinary('start', '--step', 's1')
        _, messages, report = self.slow('start', '--step', 's1')
        self.assertEqual((report['code'], '\n'.join(messages)), (ordinary.returncode, ordinary.stderr.strip()))

    def test_version_reads_no_sources(self):
        output, _, report = self.slow('--version')
        self.assertIn('Mission Control ', output)
        self.assertFalse(report['read'])
        self.assertEqual(sorted(report['kinds']), ['mission_control.cli', 'mission_control.loader', 'mission_control.settings'])

    def test_a_broken_module_is_an_internal_error_not_a_refusal(self):
        with open(self.scripts / 'mission_control/fsio.py', 'a', encoding='utf-8') as handle:
            handle.write('def (\n')
        _, messages, report = self.slow('status')
        self.assertEqual(report['code'], 2)
        self.assertIn('internal error: SyntaxError', messages[-1])
        self.assertEqual(self.slow('--version')[2]['code'], 0)

    def test_a_linked_module_is_left_to_the_ordinary_import(self):
        module = self.scripts / 'mission_control/publication.py'
        module.rename(self.root / 'publication.py')
        module.symlink_to(self.root / 'publication.py')
        _, messages, report = self.slow('validate', '--contract', 'contract.json')
        self.assertEqual(report['code'], 0, messages)
        self.slow('init', '--contract', 'contract.json')
        self.assertEqual(self.slow('metrics')[2]['kinds']['mission_control.publication'], 'SourceFileLoader')

    def test_the_identity_notices_a_module_changed_after_it_was_loaded(self):
        code = ('import sys; sys.path.insert(0, sys.argv[1])\n'
                'from mission_control import loader\n'
                'loader.on_slow_filesystem = lambda path: True\n'
                'loader.install()\n'
                'from mission_control import budgets, cache\n'
                'before = cache.engine_fingerprint()\n'
                'assert before == cache.engine_fingerprint()\n'
                'open(budgets.__file__, "a").write("\\n# changed\\n")\n'
                'print(before != cache.engine_fingerprint())\n')
        result = subprocess.run([sys.executable, '-c', code, str(self.scripts)], capture_output=True, text=True)
        self.assertEqual(result.stdout.strip(), 'True', result.stderr)


class SearchPath(unittest.TestCase):
    def test_the_skill_directory_is_not_searched_for_other_modules(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'scripts'
            shutil.copytree(ROOT / 'scripts', target, ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copyfile(ROOT / 'VERSION', Path(temporary) / 'VERSION')
            for name in ('json.py', 'argparse.py'):
                (target / name).write_text('raise SystemExit("imported the wrong module")\n')
            result = subprocess.run([sys.executable, os.path.relpath(target / 'mission.py', temporary), 'coverage'],
                                    cwd=temporary, capture_output=True, text=True)
            self.assertIn('mission directory does not exist', result.stderr)

    def test_loading_the_entrypoint_as_a_module_keeps_the_search_path(self):
        code = ('import runpy, sys\nbefore = [entry for entry in sys.path]\nrunpy.run_path(sys.argv[1])\n'
                'print(all(entry in sys.path for entry in before + [sys.argv[2]]))\n')
        scripts = str(ROOT / 'scripts')
        result = subprocess.run([sys.executable, '-c', code, scripts + '/mission.py', scripts], capture_output=True, text=True,
                                env=dict(os.environ, PYTHONPATH=scripts))
        self.assertEqual(result.stdout.strip(), 'True', result.stderr)


if __name__ == '__main__':
    unittest.main()
