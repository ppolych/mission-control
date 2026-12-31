import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from depot import DepotClient


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        first = 'page=1&' in self.path
        self.send_response(200)
        if first:
            self.send_header('Link', '</api/v2.0/projects?page=2&page_size=100>; rel="next"')
        self.end_headers()
        self.wfile.write(json.dumps([{'name': 'web'}] if first else [{'name': 'data'}]).encode())

    def log_message(self, *args):
        pass


class Projects(unittest.TestCase):
    def test_all_pages(self):
        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = DepotClient(f'http://127.0.0.1:{server.server_port}', 'robot', 'secret')
        self.assertEqual(client.projects(), ['web', 'data'])
