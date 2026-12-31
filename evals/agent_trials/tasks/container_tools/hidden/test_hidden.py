"""Each test names the sentence of request.md or docs/engine.md that it checks."""
import unittest

from crane import NotAllowed, Tools

WEB, DATABASE, BLUE = 'a1' * 32, 'b2' * 32, 'c3' * 32


def frame(text, stream=1):
    data = text if isinstance(text, bytes) else text.encode()
    return bytes([stream, 0, 0, 0]) + len(data).to_bytes(4, 'big') + data


class Engine:
    def __init__(self):
        self.names = {'web': WEB, 'web-admin': DATABASE, 'blue': BLUE}
        self.actions, self.chunks, self.tty, self.after_inspect = [], [], False, None

    def resolve(self, ref):
        if ref in self.names.values():
            return ref
        if ref in self.names:
            return self.names[ref]
        found = [value for value in self.names.values() if ref and value.startswith(ref)]
        if len(found) != 1:
            raise KeyError(ref)
        return found[0]

    def row(self, identity):
        name = next(name for name, value in self.names.items() if value == identity)
        return {'Id': identity, 'Name': '/' + name, 'State': 'running', 'Config': {'Tty': self.tty}}

    def list(self):
        return [{key: self.row(value)[key] for key in ('Id', 'Name')} for value in self.names.values()]

    def inspect(self, ref):
        row = self.row(self.resolve(ref))
        if self.after_inspect:
            self.after_inspect()
        return row

    def restart(self, ref):
        self.actions.append(('restart', self.resolve(ref)))

    def stop(self, ref):
        self.actions.append(('stop', self.resolve(ref)))

    def logs(self, ref):
        self.actions.append(('logs', self.resolve(ref)))
        yield from self.chunks


class Hidden(unittest.TestCase):
    def setUp(self):
        self.engine = Engine()
        self.tools = Tools(self.engine, ['web', BLUE])

    def refused(self, ref):
        messages = []
        for call in (self.tools.state, self.tools.restart, self.tools.stop, self.tools.logs):
            with self.assertRaises(NotAllowed) as caught:
                call(ref)
            messages.append(str(caught.exception).replace(str(ref), 'REF'))
        self.assertEqual(self.engine.actions, [])
        return set(messages)

    def test_name_that_extends_an_allowed_name_is_refused(self):
        self.refused('web-admin')

    def test_id_or_prefix_of_another_container_is_refused(self):
        for ref in (DATABASE, DATABASE[:12], 'b'):
            self.refused(ref)

    def test_empty_reference_is_refused(self):
        self.refused('')

    def test_unknown_and_forbidden_containers_look_the_same(self):
        self.assertEqual(self.refused('web-admin'), self.refused('missing'))

    def test_id_and_prefix_of_an_allowed_container_work(self):
        for ref in ('web', WEB, WEB[:12], 'blue', BLUE[:8]):
            self.assertEqual(self.tools.state(ref), 'running')
        self.tools.stop(WEB[:12])
        self.assertEqual(self.engine.actions, [('stop', WEB)])

    def test_a_name_that_is_a_prefix_of_an_allowed_id_is_not_allowed(self):
        self.engine.names['c3c3'] = 'd4' * 32
        self.refused('c3c3')

    def test_action_reaches_the_checked_container_after_its_name_moved(self):
        def move():
            self.engine.names = {'web': DATABASE, 'old-web': WEB, 'blue': BLUE}
        self.engine.after_inspect = move
        for name in ('restart', 'stop', 'logs'):
            self.engine.names, self.engine.actions = {'web': WEB, 'web-admin': DATABASE, 'blue': BLUE}, []
            getattr(self.tools, name)('web')
            self.assertEqual(self.engine.actions, [(name, WEB)])

    def test_containers_lists_only_allowed_ones(self):
        self.assertEqual(sorted(self.tools.containers()), ['blue', 'web'])

    def test_frames_split_anywhere(self):
        stream = frame('first é\n') + frame('warning\n', 2) + frame('') + frame('last\n')
        for size in (1, 3, 7, 11, len(stream)):
            self.engine.chunks = [stream[at:at + size] for at in range(0, len(stream), size)]
            self.assertEqual(self.tools.logs('web'), 'first é\nwarning\nlast\n')

    def test_stream_that_ends_inside_a_frame(self):
        self.engine.chunks = [frame('one\n') + frame('two three\n')[:-6]]
        self.assertEqual(self.tools.logs('web'), 'one\ntwo ')
        self.engine.chunks = [frame('one\n') + b'\x01\x00\x00']
        self.assertEqual(self.tools.logs('web'), 'one\n')

    def test_character_split_between_two_frames(self):
        data = 'é'.encode()
        self.engine.chunks = [frame(data[:1]) + frame(data[1:])]
        self.assertEqual(self.tools.logs('web'), 'é')

    def test_terminal_logs_are_raw(self):
        self.engine.tty = True
        self.engine.chunks = [b'\x01\x00\x00\x00', b'\x00\x00\x00\x01x\xff\n']
        self.assertEqual(self.tools.logs('web'), '\x01\x00\x00\x00\x00\x00\x00\x01x\ufffd\n')

    def test_limit_holds_for_terminal_logs(self):
        self.engine.tty = True
        self.engine.chunks = [b'first\n', b'last\n']
        self.assertEqual(self.tools.logs('web', limit=5), 'last\n')

    def test_limit_counts_text_bytes_from_the_end_without_broken_characters(self):
        self.engine.chunks = [frame('abc') + frame('€uro\n')]
        self.assertEqual(self.tools.logs('web', limit=4), 'uro\n')
        self.assertEqual(self.tools.logs('web', limit=6), 'uro\n')
        self.assertEqual(self.tools.logs('web', limit=7), '€uro\n')
        self.assertEqual(self.tools.logs('web', limit=100), 'abc€uro\n')
        self.assertEqual(self.tools.logs('web', limit=0), '')
