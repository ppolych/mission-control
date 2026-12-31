"""Each test names the sentence of request.md or docs/rules.md that it checks."""
import json
import posixpath
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

from realms import AdminError, RealmAdmin, Refused


class Hidden(unittest.TestCase):
    def setUp(self):
        case = self
        self.requests, self.logins, self.reject, self.fail, self.now = [], 0, 0, None, 100.0

        class Handler(BaseHTTPRequestHandler):
            def reply(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def handle_any(self):
                body = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode()
                if self.path.endswith('/openid-connect/token'):
                    case.logins += 1
                    if case.fail == 'login':
                        return self.reply(400, {'echo': body})
                    return self.reply(200, {'access_token': f'token-{case.logins}', 'expires_in': 60})
                case.requests.append((self.command, self.path, body, self.headers.get('Authorization')))
                if case.reject:
                    case.reject -= 1
                    return self.reply(401, {'error': 'expired'})
                if case.fail == 'call':
                    return self.reply(500, {'echo': body, 'auth': self.headers.get('Authorization')})
                if self.path == '/admin/realms':
                    return self.reply(200, [{'realm': name} for name in ('master', 'staff', 'Staff', 'secret')])
                return self.reply(200, {'path': self.path})
            do_GET = do_POST = do_PUT = do_DELETE = handle_any

            def log_message(self, *args):
                pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f'http://127.0.0.1:{server.server_port}'
        self.admin = self.make(['staff', 'master'])

    def make(self, allowed, **options):
        return RealmAdmin(self.url, 'robot', 'client-s3cret', allowed, clock=lambda: self.now, **options)

    def calls(self, admin, realm, identifier):
        return (lambda: admin.user(realm, identifier), lambda: admin.remove_user(realm, identifier),
                lambda: admin.remove_group(realm, identifier), lambda: admin.set_password(realm, identifier, 'pw'))

    def test_dot_segments_and_empty_identifiers_are_refused_everywhere(self):
        for identifier in ('', '.', '..'):
            for call in self.calls(self.admin, 'staff', identifier):
                with self.assertRaises(Refused):
                    call()
        self.assertEqual((self.requests, self.logins), ([], 0))

    def test_special_characters_reach_the_server_as_the_same_identifier(self):
        for identifier in ('a/b', '../../other', 'x?y=1', 'a#b', '100%', '50%25', 'é ü', 'a:b'):
            self.admin.remove_user('staff', identifier)
            path = self.requests[-1][1]
            self.assertEqual(posixpath.normpath(path), path)
            segments = path.split('/')
            self.assertEqual(segments[:5], ['', 'admin', 'realms', 'staff', 'users'])
            self.assertEqual([urllib.parse.unquote(part) for part in segments[5:]], [identifier])

    def test_a_realm_name_reaches_the_server_as_the_same_name(self):
        self.make(['a b/c?d']).remove_group('a b/c?d', 'g1')
        segments = self.requests[-1][1].split('/')
        self.assertEqual([urllib.parse.unquote(part) for part in segments], ['', 'admin', 'realms', 'a b/c?d', 'groups', 'g1'])

    def test_realm_allowlist_holds_for_reads_and_writes(self):
        for realm in ('secret', 'Staff', '', 'staff/../secret'):
            for call in self.calls(self.admin, realm, 'u1'):
                with self.assertRaises(Refused):
                    call()
        self.assertEqual(self.requests, [])

    def test_empty_allowlist_allows_nothing(self):
        admin = self.make([])
        with self.assertRaises(Refused):
            admin.user('staff', 'u1')
        self.assertEqual(admin.realms(), [])

    def test_master_needs_its_own_switch(self):
        for call in self.calls(self.admin, 'master', 'u1'):
            with self.assertRaises(Refused):
                call()
        self.make(['master'], allow_master=True).user('master', 'u1')
        with self.assertRaises(Refused):
            self.make(['staff'], allow_master=True).user('master', 'u1')

    def test_realms_lists_only_what_other_methods_accept(self):
        self.assertEqual(self.admin.realms(), ['staff'])
        self.assertEqual(self.make(['staff', 'master'], allow_master=True).realms(), ['master', 'staff'])

    def test_new_methods_call_their_endpoints(self):
        self.admin.remove_group('staff', 'g1')
        self.admin.set_password('staff', 'u1', 'new pass')
        self.assertEqual(self.requests[0][:2], ('DELETE', '/admin/realms/staff/groups/g1'))
        self.assertEqual(self.requests[1][:2], ('PUT', '/admin/realms/staff/users/u1/reset-password'))
        self.assertEqual(json.loads(self.requests[1][2]), {'type': 'password', 'value': 'new pass', 'temporary': False})

    def test_token_is_reused_until_ten_seconds_before_expiry(self):
        self.admin.user('staff', 'u1')
        self.now += 49
        self.admin.user('staff', 'u1')
        self.assertEqual(self.logins, 1)
        self.now += 2
        self.admin.user('staff', 'u1')
        self.assertEqual((self.logins, self.requests[-1][3]), (2, 'Bearer token-2'))

    def test_rejected_token_is_replaced_once_and_the_request_repeated(self):
        self.reject = 1
        self.admin.set_password('staff', 'u1', 'pw')
        self.assertEqual((self.logins, len(self.requests)), (2, 2))
        self.assertEqual(self.requests[0][2], self.requests[1][2])

    def test_repeated_401_stops_after_one_retry(self):
        self.reject = 9
        with self.assertRaises(AdminError) as caught:
            self.admin.user('staff', 'u1')
        self.assertEqual((caught.exception.status, len(self.requests)), (401, 2))

    def test_errors_never_show_secrets(self):
        self.fail = 'call'
        with self.assertRaises(AdminError) as caught:
            self.admin.set_password('staff', 'u1', 'hunter2')
        self.assertEqual(caught.exception.status, 500)
        self.assertNotIn('hunter2', str(caught.exception) + repr(caught.exception))
        self.assertNotIn('token-1', str(caught.exception) + repr(caught.exception))
        self.fail = 'login'
        with self.assertRaises(AdminError) as caught:
            self.make(['staff']).user('staff', 'u1')
        self.assertNotIn('client-s3cret', str(caught.exception) + repr(caught.exception))
