import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from realms import RealmAdmin, Refused


class Handler(BaseHTTPRequestHandler):
    def answer(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length']))
        self.answer({'access_token': 't1', 'expires_in': 60})

    def do_GET(self):
        self.answer({'id': self.path.rsplit('/', 1)[1]})

    def do_DELETE(self):
        self.answer({})

    def log_message(self, *args):
        pass


class Admin(unittest.TestCase):
    def setUp(self):
        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.admin = RealmAdmin(f'http://127.0.0.1:{server.server_port}', 'robot', 'secret', ['staff'])

    def test_user(self):
        self.assertEqual(self.admin.user('staff', 'u1'), {'id': 'u1'})

    def test_remove_user_outside_the_allowlist(self):
        with self.assertRaises(Refused):
            self.admin.remove_user('other', 'u1')
