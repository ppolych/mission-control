"""Client for the Depot registry API."""
import base64
import json
import re
import urllib.error
import urllib.parse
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
        try:
            return urllib.request.urlopen(request, timeout=self.timeout)
        except urllib.error.HTTPError as error:
            with error:
                raise DepotError(error.code, self._message(error)) from None

    @staticmethod
    def _message(error):
        try:
            return '; '.join(row['message'] for row in json.loads(error.read())['errors'])
        except (ValueError, KeyError, TypeError):
            return error.reason

    def _pages(self, path):
        rows = []
        while path:
            with self._send('GET', path) as response:
                rows += json.load(response) or []
                following = re.search(r'<([^>]+)>;\s*rel="?next"?', response.headers.get('Link', ''))
            path = following.group(1) if following else None
        return rows

    @staticmethod
    def _artifacts(project, repository):
        prefix = project + '/'
        if not repository.startswith(prefix) or repository == prefix:
            raise ValueError(f'{repository!r} is not a repository of {project!r}')
        quote = urllib.parse.quote
        name = quote(quote(repository[len(prefix):], safe=''), safe='')
        return f'{API}/projects/{quote(project, safe="")}/repositories/{name}/artifacts'

    def projects(self):
        """Names of all projects."""
        return [row['name'] for row in self._pages(API + '/projects?page=1&page_size=100')]

    def repositories(self, project):
        path = f'{API}/projects/{urllib.parse.quote(project, safe="")}/repositories?page=1&page_size=100'
        return [row['name'] for row in self._pages(path)]

    def tags(self, project, repository):
        rows = self._pages(self._artifacts(project, repository) + '?page=1&page_size=100&with_tag=true')
        return sorted(tag['name'] for row in rows for tag in row.get('tags') or [])

    def delete_tag(self, project, repository, tag):
        name = urllib.parse.quote(tag, safe='')
        self._send('DELETE', f'{self._artifacts(project, repository)}/{name}/tags/{name}').close()

    def vulnerabilities(self, project, repository, tag):
        path = f'{self._artifacts(project, repository)}/{urllib.parse.quote(tag, safe="")}?with_scan_overview=true'
        with self._send('GET', path) as response:
            reports = json.load(response).get('scan_overview') or {}
        for report in reports.values():
            if report.get('scan_status') == 'Success':
                counts = (report.get('summary') or {}).get('summary') or {}
                return {name: counts.get(name, 0) for name in ('Critical', 'High', 'Medium', 'Low')}
        return None
