"""Client for the Depot registry API."""
import base64
import json
import re
import urllib.error
import urllib.request

API = '/api/v2.0'


class DepotError(Exception):
    def __init__(self, status, message):
        super().__init__(f'Depot answered {status}: {message}')
        self.status = status


class DepotClient:
    def __init__(self, server, user, password, timeout=10):
        self.server = server.rstrip('/')
        self.timeout = timeout
        self._auth = 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()

    def _send(self, method, path):
        request = urllib.request.Request(self.server + path, method=method, headers={'Authorization': self._auth})
        return urllib.request.urlopen(request, timeout=self.timeout)

    def projects(self):
        """Names of all projects."""
        names, path = [], API + '/projects?page=1&page_size=100'
        while path:
            with self._send('GET', path) as response:
                names += [row['name'] for row in json.load(response)]
                following = re.search(r'<([^>]+)>;\s*rel="next"', response.headers.get('Link', ''))
            path = following.group(1) if following else None
        return names
