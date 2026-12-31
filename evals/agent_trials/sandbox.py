"""Run one command that sees the system read-only, an empty home and a single writable workspace."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

HOME = '/home/dev'
WORKSPACE = HOME + '/work/app'
SKILLS = '/opt/tools'
CREDENTIALS = Path.home() / '.claude/.credentials.json'
SYSTEM = ['--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
          '--symlink', 'usr/sbin', '/sbin', '--ro-bind', '/etc', '/etc', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--tmpfs', '/home']


def available():
    return shutil.which('bwrap') is not None


def base(workspace, *, writable=True, network=True):
    command = ['bwrap', '--die-with-parent', '--new-session', '--unshare-pid', '--unshare-ipc', *SYSTEM]
    if network:
        # Name resolution can live behind a link that leaves /etc.
        for path in ('/run/systemd/resolve', '/mnt/wsl'):
            command += ['--ro-bind-try', path, path]
    else:
        command += ['--unshare-net']
    return command + ['--dir', HOME, '--bind' if writable else '--ro-bind', str(workspace), WORKSPACE, '--chdir', WORKSPACE,
                      '--clearenv', '--setenv', 'HOME', HOME, '--setenv', 'LANG', 'C.UTF-8', '--setenv', 'TERM', 'dumb']


def agent_command(workspace, agent, skills, arguments):
    """The agent's own login is readable and cannot be changed; nothing else of the user is visible."""
    command = base(workspace) + ['--ro-bind', str(agent), '/opt/agent/claude', '--dir', HOME + '/.claude',
                                 '--ro-bind', str(CREDENTIALS), HOME + '/.claude/.credentials.json',
                                 '--setenv', 'PATH', '/opt/agent:/usr/bin:/bin', '--setenv', 'DISABLE_AUTOUPDATER', '1']
    if skills is not None:
        command += ['--ro-bind', str(skills), SKILLS]
    return command + ['/opt/agent/claude', *arguments]


def login_minutes():
    """Minutes until the login expires. A trial cannot renew it, because the file is read-only for it."""
    login = json.loads(CREDENTIALS.read_text(encoding='utf-8')).get('claudeAiOauth', {})
    return (login.get('expiresAt', 0) / 1000 - time.time()) / 60


def run(command, output, errors, seconds):
    """The exit code, or None at the time limit, after which the whole process group is dead."""
    with open(output, 'wb') as out, open(errors, 'wb') as err:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
        try:
            return process.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            return None
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
