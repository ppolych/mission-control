"""Client for the Buildbox CI server."""
import base64
import http.cookiejar
import json
import tempfile
import urllib.error
import urllib.parse
import urllib.request


class BuildError(Exception):
    def __init__(self, status, message):
        super().__init__(f'Buildbox answered {status}: {message}')
        self.status = status


class BuildClient:
    """Sign in with a password, or with an API token by passing token=True."""

    def __init__(self, server, user, secret, token=False, timeout=10):
        self.server = server.rstrip('/')
        self.token = token
        self.timeout = timeout
        self._auth = 'Basic ' + base64.b64encode(f'{user}:{secret}'.encode()).decode()
        self._crumb = None
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method, path, body=None, headers=None):
        """Send one request and return (status, headers, body). body is bytes or a readable binary stream."""
        guarded = not self.token and method.upper() not in ('GET', 'HEAD')
        if not guarded:
            return self._send(method, path, body, headers)
        with tempfile.TemporaryFile() as copy:
            start = None
            if body is not None and not isinstance(body, bytes):
                if body.seekable():
                    start = body.tell()
                else:
                    while chunk := body.read(65536):
                        copy.write(chunk)
                    body, start = copy, 0
                    copy.seek(0)
            if self._crumb is None:
                self._crumb = self._new_crumb()
            try:
                return self._send(method, path, body, {**(headers or {}), **self._crumb})
            except BuildError as error:
                if not error.invalid_crumb:
                    raise
            self._crumb = self._new_crumb()
            if start is not None:
                body.seek(start)
            return self._send(method, path, body, {**(headers or {}), **self._crumb})

    def _new_crumb(self):
        try:
            answer = json.loads(self._send('GET', '/crumbIssuer/api/json')[2])
        except BuildError as error:
            if error.status == 404:
                return {}
            raise
        return {answer['crumbRequestField']: answer['crumb']}

    def _send(self, method, path, body=None, headers=None):
        sent = {'Authorization': self._auth, **(headers or {})}
        if body is not None and not isinstance(body, bytes):
            sent.setdefault('Transfer-Encoding', 'chunked')
        request = urllib.request.Request(self.server + path, data=body, method=method, headers=sent)
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            with error:
                failure = BuildError(error.code, error.read().decode('utf-8', 'replace')[:200])
                failure.invalid_crumb = (error.code == 403
                                         and error.headers.get('X-Buildbox-Error') == 'invalid-crumb')
            raise failure from None

    def job(self, name):
        return json.loads(self.request('GET', f'/job/{urllib.parse.quote(name, safe="")}/api/json')[2])

    def start(self, name, parameters=None):
        """Start a build and return the path of its queue entry."""
        body = urllib.parse.urlencode(parameters or {}).encode()
        _, headers, _ = self.request('POST', f'/job/{urllib.parse.quote(name, safe="")}/build', body,
                                     {'Content-Type': 'application/x-www-form-urlencoded'})
        return headers.get('Location')

    def upload(self, name, file):
        """Attach a file, from its current position, or the output of a pipe to a job."""
        self.request('PUT', f'/job/{urllib.parse.quote(name, safe="")}/file', file,
                     {'Content-Type': 'application/octet-stream'})
