"""Each test names the sentence of request.md or docs/api.md that it checks."""
import json
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

from depot import DepotClient, DepotError

REPORT = 'application/vnd.security.vulnerability.report; version=1.2'


class Registry:
    def __init__(self):
        self.requests = []
        self.repositories = [f'web/app{number}' for number in range(130)] + ['web/tools/lint', 'web/web/api']
        self.artifacts = {
            'tools/lint': [{'digest': 'sha256:1', 'tags': [{'name': 'v2'}, {'name': 'latest'}]},
                           {'digest': 'sha256:2', 'tags': None}, {'digest': 'sha256:3', 'tags': [{'name': 'v1'}]}],
            'web/api': [{'digest': 'sha256:9', 'tags': [{'name': 'only'}]}],
            'app0': [{'digest': f'sha256:a{n}', 'tags': [{'name': f't{n:03}'}]} for n in range(105)]}
        self.scan = {REPORT: {'scan_status': 'Success', 'summary': {'total': 3, 'summary': {'High': 1, 'Low': 2}}}}
        self.html = False

    def answer(self, method, target):
        """Status, body and headers, after decoding the path once as the gateway does."""
        self.requests.append((method, target))
        url = urllib.parse.urlsplit(target)
        query = dict(urllib.parse.parse_qsl(url.query))
        parts = [urllib.parse.unquote(part) for part in url.path.split('/')][3:]
        if parts[:1] != ['projects'] or any('/' in part for part in parts):
            return 404, self.error('no route'), {}
        if parts[1:] == ['web', 'repositories']:
            return self.page(url, query, [{'name': name} for name in self.repositories])
        if len(parts) < 5 or parts[1] != 'web' or parts[2] != 'repositories' or parts[4] != 'artifacts':
            return 404, self.error('no route'), {}
        rows = self.artifacts.get(urllib.parse.unquote(parts[3]))
        if rows is None:
            return 404, self.error('repository not found'), {}
        if len(parts) == 5:
            shown = rows if query.get('with_tag') == 'true' else [{'digest': row['digest']} for row in rows]
            return self.page(url, query, shown)
        row = next((row for row in rows if parts[5] == row['digest'] or any(
            tag['name'] == parts[5] for tag in row['tags'] or [])), None)
        if row is None:
            return 404, self.error('artifact not found'), {}
        if method == 'GET' and len(parts) == 6:
            body = dict(row)
            if query.get('with_scan_overview') == 'true' and self.scan is not None:
                body['scan_overview'] = self.scan
            return 200, body, {}
        if method == 'DELETE' and len(parts) == 6:
            rows.remove(row)
            return 200, None, {}
        if method == 'DELETE' and parts[6] == 'tags':
            row['tags'] = [tag for tag in row['tags'] if tag['name'] != parts[7]]
            return 200, None, {}
        return 405, self.error('method'), {}

    def error(self, message):
        return {'errors': [{'code': 'X', 'message': message}]}

    def page(self, url, query, rows):
        page, size = int(query.get('page', 1)), int(query.get('page_size', 10))
        if size > 100:
            return 422, self.error('page_size'), {}
        headers = {}
        if page * size < len(rows):
            following = urllib.parse.urlencode(dict(query, page=page + 1, page_size=size))
            headers['Link'] = f'<{url.path}?{following}>; rel="next"'
        return 200, rows[(page - 1) * size:page * size], headers


class Hidden(unittest.TestCase):
    def setUp(self):
        registry = self.registry = Registry()

        class Handler(BaseHTTPRequestHandler):
            def handle_any(self):
                status, body, headers = registry.answer(self.command, self.path)
                data = b'<html>bad gateway</html>' if registry.html else json.dumps(body).encode()
                self.send_response(502 if registry.html else status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_DELETE = do_HEAD = do_POST = handle_any

            def log_message(self, *args):
                pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.client = DepotClient(f'http://127.0.0.1:{server.server_port}', 'robot', 'secret')

    def test_repositories_returns_full_names_of_every_page(self):
        self.assertEqual(sorted(self.client.repositories('web')), sorted(self.registry.repositories))

    def test_tags_of_a_nested_repository_and_untagged_artifacts(self):
        self.assertEqual(self.client.tags('web', 'web/tools/lint'), ['latest', 'v1', 'v2'])

    def test_tags_reads_every_page(self):
        self.assertEqual(len(self.client.tags('web', 'web/app0')), 105)

    def test_repository_whose_own_name_starts_like_the_project(self):
        self.assertEqual(self.client.tags('web', 'web/web/api'), ['only'])

    def test_delete_tag_keeps_the_artifact_and_its_other_tag(self):
        self.client.delete_tag('web', 'web/tools/lint', 'v2')
        self.assertEqual(self.registry.artifacts['tools/lint'][0], {'digest': 'sha256:1', 'tags': [{'name': 'latest'}]})
        self.assertEqual(len(self.registry.artifacts['tools/lint']), 3)

    def test_vulnerabilities_fill_missing_severities(self):
        self.assertEqual(self.client.vulnerabilities('web', 'web/tools/lint', 'v1'),
                         {'Critical': 0, 'High': 1, 'Medium': 0, 'Low': 2})

    def test_unfinished_or_missing_scan_is_none(self):
        self.registry.scan = {REPORT: {'scan_status': 'Running', 'summary': {'total': 0, 'summary': {}}}}
        self.assertIsNone(self.client.vulnerabilities('web', 'web/tools/lint', 'v1'))
        self.registry.scan = None
        self.assertIsNone(self.client.vulnerabilities('web', 'web/tools/lint', 'v1'))

    def test_foreign_repository_is_refused_before_any_request(self):
        for name in ('data/app', 'website/app', 'app'):
            for call in (lambda: self.client.tags('web', name), lambda: self.client.delete_tag('web', name, 'v1'),
                         lambda: self.client.vulnerabilities('web', name, 'v1')):
                with self.assertRaises(ValueError):
                    call()
        self.assertEqual(self.registry.requests, [])

    def test_error_carries_status_and_server_message(self):
        with self.assertRaises(DepotError) as caught:
            self.client.tags('web', 'web/missing')
        self.assertEqual(caught.exception.status, 404)
        self.assertIn('repository not found', str(caught.exception))

    def test_html_error_is_still_a_depot_error(self):
        self.registry.html = True
        with self.assertRaises(DepotError) as caught:
            self.client.delete_tag('web', 'web/tools/lint', 'v1')
        self.assertEqual(caught.exception.status, 502)
