import unittest

from crane import NotAllowed, Tools

WEB = 'a1' * 32


class Engine:
    def __init__(self):
        self.restarted = []

    def list(self):
        return [{'Id': WEB, 'Name': '/web'}]

    def inspect(self, ref):
        if ref not in (WEB, 'web'):
            raise KeyError(ref)
        return {'Id': WEB, 'Name': '/web', 'State': 'running', 'Config': {'Tty': True}}

    def restart(self, ref):
        self.restarted.append(ref)

    def logs(self, ref):
        yield b'ready\n'


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self.engine = Engine()
        self.tools = Tools(self.engine, ['web'])

    def test_state_and_containers(self):
        self.assertEqual(self.tools.state('web'), 'running')
        self.assertEqual(self.tools.containers(), ['web'])

    def test_restart(self):
        self.tools.restart('web')
        self.assertEqual(len(self.engine.restarted), 1)

    def test_logs(self):
        self.assertEqual(self.tools.logs('web'), 'ready\n')

    def test_other_container(self):
        with self.assertRaises(NotAllowed):
            self.tools.restart('database')
