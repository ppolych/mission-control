"""A check ends with the controller, and a command's result survives output that cannot be written."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from strict_fixture import StrictFixture
from v3_fixture import V3Fixture

CLI = str(Path(__file__).resolve().parents[1] / 'scripts/mission.py')


class ChecksEndWithTheController(V3Fixture):
    def group_exists(self, group):
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True  # macOS answers this for a group that only holds an unreaped process
        return True

    def test_a_terminated_controller_leaves_no_check_running(self):
        self.data['steps'][0]['verify'] = [['exec', 'echo $$ >> log; sleep 60; echo end >> log']]
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        for number in (signal.SIGTERM, signal.SIGHUP):
            log = self.root / 'log'
            log.unlink(missing_ok=True)
            process = subprocess.Popen([sys.executable, CLI, '--mission', str(self.mission), 'verify', '--step', 'one'],
                                       cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 20
            while not (log.exists() and log.read_text().endswith('\n')) and time.monotonic() < deadline:
                time.sleep(0.02)
            process.send_signal(number)
            self.assertEqual(process.wait(timeout=20), 128 + number)
            group = int(log.read_text())
            deadline = time.monotonic() + 20
            while self.group_exists(group) and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertFalse(self.group_exists(group))
        self.assertEqual(self.state()['steps']['one']['status'], 'in_progress')


class OutputAndSettings(StrictFixture):
    def run_with(self, stdout, *args, **environment):
        return subprocess.run([sys.executable, CLI, '--mission', str(self.mission), *args], cwd=self.root, stdout=stdout,
                              stderr=subprocess.PIPE, text=True, env={**os.environ, **environment})

    def checks(self, *check):
        return subprocess.run([sys.executable, CLI, 'checks', '--single', *check], cwd=self.root, capture_output=True, text=True)

    def test_a_closed_pipe_keeps_the_exit_code(self):
        self.init()
        read, write = os.pipe()
        os.close(read)
        with os.fdopen(write, 'w') as closed:
            result = self.run_with(closed, 'handoff', '--compact')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('output could not be written', result.stderr)

    def test_a_name_outside_the_encoding_does_not_stop_a_report(self):
        self.init()
        with open(self.root / 'names.py', 'w') as script:
            script.write('import runpy, sys\nsys.argv = ["mission.py", "--version"]\n'
                         'try:\n    runpy.run_path(' + repr(CLI) + ', run_name="__main__")\nexcept SystemExit:\n    pass\nprint("bad\\udcff")\n')
        result = subprocess.run([sys.executable, str(self.root / 'names.py')], capture_output=True, text=True,
                                env={**os.environ, 'PYTHONIOENCODING': 'utf-8:strict'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('bad\\udcff', result.stdout)

    def test_a_bad_timeout_setting_is_named(self):
        for value in ('soon', '-1', 'nan'):
            result = self.run_with(subprocess.PIPE, 'status', VERIFY_TIMEOUT=value)
            self.assertEqual(result.returncode, 2)
            self.assertIn('VERIFY_TIMEOUT must be finite and positive', result.stderr)

    def test_a_dash_names_a_file_and_not_the_standard_input(self):
        self.write('-', 'old\n')
        result = self.checks('not_grep', 'old', '-')
        self.assertEqual(result.returncode, 1, result.stderr)
        result = self.checks('grep', 'old', '-')
        self.assertEqual(result.returncode, 0, result.stderr)
