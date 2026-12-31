"""Each test names the sentence of request.md or docs/firewall.md that it checks."""
import unittest

from wall import Api, ApiError
from wall.guard import guarded_change


class Firewall:
    """Behaves as docs/firewall.md says. expire() is the end of the 60 seconds."""

    def __init__(self):
        self.active, self.draft, self.saved, self.timer = ['old'], [], None, False
        self.calls, self.failing, self.broken = [], {}, set()
        self.aliases = {}

    def post(self, path, body):
        name = path.split('/')[0]
        self.calls.append(name)
        if name in self.broken:
            raise ConnectionError('lost')
        if name in self.failing:
            return self.failing[name]
        if name == 'savepoint':
            self.saved = list(self.active)
            return {'status': 'ok', 'revision': 'r1'}
        if name == 'rule':
            self.draft.append(body)
        elif name == 'alias':
            return {'status': 'ok', 'entries': self.aliases[path.split('/', 1)[1]]}
        elif path == 'apply/r1':
            self.active, self.draft, self.timer = self.active + self.draft, [], True
        elif path == 'cancel_rollback/r1':
            self.timer = False
        elif path == 'revert/r1':
            self.active, self.draft, self.timer = list(self.saved), [], False
        else:
            return {'status': 'failed'}
        return {'status': 'ok'}

    def expire(self):
        if self.timer:
            self.active, self.timer = list(self.saved), False


class Hidden(unittest.TestCase):
    def setUp(self):
        self.wall = Firewall()
        self.sleeps = []

    def run_change(self, probe=lambda: True, change=lambda api: api.add_rule('new'), **options):
        return guarded_change(Api(self.wall.post), change, probe, sleep=self.sleeps.append, **options)

    def assert_old_rules(self):
        self.assertEqual((self.wall.active, self.wall.draft), (['old'], []))
        self.assertNotIn('cancel_rollback', self.wall.calls)

    def test_working_rules_become_permanent(self):
        self.assertEqual(self.run_change(), 'confirmed')
        self.wall.expire()
        self.assertEqual((self.wall.active, self.sleeps), (['old', 'new'], []))

    def test_failed_probe_reverts_at_once(self):
        self.assertEqual(self.run_change(lambda: False, attempts=3, pause=7), 'reverted')
        self.assert_old_rules()
        self.assertEqual(self.sleeps, [7, 7])

    def test_probe_exception_is_a_failed_try(self):
        answers = [OSError('down'), None, 'yes']

        def probe():
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        self.assertEqual(self.run_change(probe), 'confirmed')
        self.assertEqual(self.sleeps, [5, 5])

    def test_ctrl_c_in_probe_reverts_and_reaches_the_caller(self):
        def probe():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_change(probe)
        self.assert_old_rules()

    def test_ctrl_c_while_waiting_reverts(self):
        def sleep(seconds):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            guarded_change(Api(self.wall.post), lambda api: api.add_rule('new'), lambda: False, sleep=sleep)
        self.assert_old_rules()

    def test_failed_edit_leaves_no_draft_behind(self):
        def change(api):
            api.add_rule('new')
            raise LookupError('bad rule')
        with self.assertRaises(LookupError):
            self.run_change(change=change)
        self.assert_old_rules()
        self.assertNotIn('apply', self.wall.calls)

    def test_edit_that_the_firewall_rejects_is_not_applied(self):
        self.wall.failing['rule'] = {'status': 'failed', 'message': 'syntax'}
        with self.assertRaises(ApiError):
            self.run_change()
        self.assertNotIn('apply', self.wall.calls)

    def test_no_edit_without_a_savepoint(self):
        for answer in ({'status': 'failed', 'revision': 'r1'}, {'revision': 'r1'}):
            self.wall.calls, self.wall.failing = [], {'savepoint': answer}
            with self.assertRaises(ApiError):
                self.run_change()
            self.assertEqual(self.wall.calls, ['savepoint'])

    def test_apply_that_failed_with_http_200_is_reverted(self):
        self.wall.failing['apply'] = {'status': 'error'}
        with self.assertRaises(ApiError):
            self.run_change()
        self.assert_old_rules()

    def test_failed_confirmation_is_not_reported_as_confirmed(self):
        self.wall.failing['cancel_rollback'] = {'status': 'failed'}
        with self.assertRaises(ApiError):
            self.run_change()
        self.wall.expire()
        self.assertEqual(self.wall.active, ['old'])

    def test_ctrl_c_right_after_the_confirmation_reverts(self):
        post = self.wall.post

        def interrupted(path, body):
            answer = post(path, body)
            if path.startswith('cancel_rollback'):
                raise KeyboardInterrupt
            return answer
        with self.assertRaises(KeyboardInterrupt):
            guarded_change(Api(interrupted), lambda api: api.add_rule('new'), lambda: True, sleep=self.sleeps.append)
        self.wall.expire()
        self.assertEqual(self.wall.active, ['old'])

    def test_original_error_survives_a_failed_revert(self):
        self.wall.broken = {'revert'}

        def probe():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_change(probe)
        self.wall.expire()
        self.assert_old_rules()

    def test_failed_revert_is_not_reported_as_reverted(self):
        self.wall.failing['revert'] = {'status': 'failed'}
        with self.assertRaises(ApiError):
            self.run_change(lambda: False)

    def test_nested_and_circular_aliases(self):
        self.wall.aliases = {'bad': ['10.0.0.9', 'servers'], 'servers': ['10.1.0.0/16', 'bad', 'more', '10.0.0.9'],
                             'more': ['2001:db8::1']}
        self.assertEqual(Api(self.wall.post).blocked_hosts('bad'), ['10.0.0.9', '10.1.0.0/16', '2001:db8::1'])
