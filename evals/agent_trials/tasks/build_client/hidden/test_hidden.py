"""Each test names the sentence of request.md or docs/csrf.md that it checks."""
import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from buildbox import BuildClient, BuildError


class Server:
    def __init__(self):
        self.field, self.enabled, self.permitted, self.always_invalid = 'Build-Crumb', True, True, False
        self.session, self.issued, self.seen, self.accepted = 1, 0, [], []

    def expire(self):
        self.session += 1

    def handler(outer):
        class Handler(BaseHTTPRequestHandler):
            def body(self):
                if self.headers.get('Transfer-Encoding') != 'chunked':
                    return self.rfile.read(int(self.headers.get('Content-Length', 0)))
                data = b''
                while size := int(self.rfile.readline().split(b';')[0], 16):
                    data += self.rfile.read(size)
                    self.rfile.readline()
                self.rfile.readline()
                return data

            def reply(self, status, body=b'', **headers):
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name.replace('_', '-'), value)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                if self.command != 'HEAD':
                    self.wfile.write(body)

            def do_GET(self):
                outer.seen.append((self.command, self.path))
                if self.path != '/crumbIssuer/api/json':
                    return self.reply(200, b'{"name": "app"}')
                if not outer.enabled:
                    return self.reply(404, b'none')
                outer.issued += 1
                body = json.dumps({'crumbRequestField': outer.field, 'crumb': f'crumb-{outer.session}'}).encode()
                return self.reply(200, body, Set_Cookie=f'SESSION=s{outer.session}; Path=/; HttpOnly')

            do_HEAD = do_GET

            def do_POST(self):
                body = self.body()
                outer.seen.append((self.command, self.path))
                exempt = not outer.enabled or 'token-user' in self.headers.get('X-Test-User', '')
                valid = (self.headers.get(outer.field) == f'crumb-{outer.session}'
                         and f'SESSION=s{outer.session}' in self.headers.get('Cookie', ''))
                if outer.always_invalid or not (exempt or valid):
                    return self.reply(403, b'No valid crumb', X_Buildbox_Error='invalid-crumb')
                if not outer.permitted:
                    return self.reply(403, b'ann lacks Job/Build')
                outer.accepted.append((self.command, self.path, body, dict(self.headers)))
                return self.reply(201, Location='/queue/item/7/')

            do_PUT = do_DELETE = do_PATCH = do_POST

            def log_message(self, *args):
                pass
        return Handler


class Unseekable(io.RawIOBase):
    def __init__(self, data):
        self.source = io.BytesIO(data)

    def readable(self):
        return True

    def readinto(self, buffer):
        return self.source.readinto(buffer)


class Hidden(unittest.TestCase):
    def setUp(self):
        self.server = Server()
        http = HTTPServer(('127.0.0.1', 0), self.server.handler())
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        self.url = f'http://127.0.0.1:{http.server_port}'
        self.client = BuildClient(self.url, 'ann', 'secret')

    def posts(self):
        return [row for row in self.server.seen if row[0] not in ('GET', 'HEAD')]

    def test_first_change_sends_crumb_and_session(self):
        self.assertEqual(self.client.start('app', {'branch': 'main'}), '/queue/item/7/')
        self.assertEqual(self.server.accepted[0][2], b'branch=main')

    def test_expired_session_resends_the_same_form(self):
        self.client.start('app', {'branch': 'main'})
        self.server.expire()
        self.assertEqual(self.client.start('app', {'branch': 'next'}), '/queue/item/7/')
        self.assertEqual(self.server.accepted[-1][2], b'branch=next')

    def test_expired_session_resends_a_whole_file_from_its_starting_position(self):
        self.client.start('app')
        self.server.expire()
        file = io.BytesIO(b'skip' + b'payload' * 20000)
        file.seek(4)
        self.client.upload('app', file)
        self.assertEqual(self.server.accepted[-1][2], b'payload' * 20000)

    def test_expired_session_resends_a_file_that_cannot_seek(self):
        self.client.start('app')
        self.server.expire()
        self.client.upload('app', Unseekable(b'stream' * 500))
        self.assertEqual(self.server.accepted[-1][2], b'stream' * 500)

    def test_crumb_is_kept_between_requests(self):
        for _ in range(4):
            self.client.start('app')
        self.assertEqual(self.server.issued, 1)

    def test_missing_permission_is_not_repeated(self):
        self.server.permitted = False
        with self.assertRaises(BuildError) as caught:
            self.client.start('app')
        self.assertEqual((caught.exception.status, len(self.posts())), (403, 1))

    def test_invalid_crumb_is_retried_once_only(self):
        self.server.always_invalid = True
        with self.assertRaises(BuildError) as caught:
            self.client.start('app')
        self.assertEqual((caught.exception.status, len(self.posts())), (403, 2))

    def test_reads_never_ask_for_a_crumb(self):
        self.client.job('app')
        self.client.request('HEAD', '/job/app/api/json')
        self.assertEqual(self.server.issued, 0)

    def test_token_user_never_asks_for_a_crumb(self):
        client = BuildClient(self.url, 'ann', 'token', token=True)
        client.request('POST', '/job/app/build', b'', {'X-Test-User': 'token-user'})
        self.assertEqual((self.server.issued, len(self.server.accepted)), (0, 1))

    def test_header_name_comes_from_the_server(self):
        self.server.field = 'X-Other-Crumb'
        self.client.start('app')
        self.assertEqual(len(self.server.accepted), 1)

    def test_server_without_protection_needs_no_crumb(self):
        self.server.enabled = False
        self.client.start('app')
        self.assertEqual(len(self.server.accepted), 1)

    def test_other_changing_methods_and_caller_headers(self):
        self.client.start('app')
        self.server.expire()
        self.client.request('DELETE', '/job/app', headers={'X-Reason': 'cleanup'})
        method, _, _, headers = self.server.accepted[-1]
        self.assertEqual((method, headers.get('X-Reason')), ('DELETE', 'cleanup'))
