import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from buildbox import BuildClient, BuildError


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == '/job/app/api/json' else 404)
        self.end_headers()
        self.wfile.write(b'{"name": "app"}')

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length', 0)))
        self.send_response(201)
        self.send_header('Location', '/queue/item/7/')
        self.end_headers()

    def log_message(self, *args):
        pass


class Client(unittest.TestCase):
    def setUp(self):
        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.client = BuildClient(f'http://127.0.0.1:{server.server_port}', 'ann', 'secret', token=True)

    def test_job(self):
        self.assertEqual(self.client.job('app'), {'name': 'app'})

    def test_missing_job(self):
        with self.assertRaises(BuildError) as caught:
            self.client.job('other')
        self.assertEqual(caught.exception.status, 404)

    def test_start_returns_queue_entry(self):
        self.assertEqual(self.client.start('app', {'branch': 'main'}), '/queue/item/7/')
