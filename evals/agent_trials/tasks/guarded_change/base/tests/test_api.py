import unittest

from wall import Api


class ApiTest(unittest.TestCase):
    def test_savepoint(self):
        self.assertEqual(Api(lambda path, body: {'status': 'ok', 'revision': 'r1'}).savepoint(), 'r1')

    def test_blocked_hosts(self):
        api = Api(lambda path, body: {'status': 'ok', 'entries': ['10.0.0.2', '10.0.0.1']})
        self.assertEqual(api.blocked_hosts('bad'), ['10.0.0.1', '10.0.0.2'])
