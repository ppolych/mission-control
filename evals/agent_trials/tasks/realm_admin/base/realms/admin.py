"""Realm administration for automated callers."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request


class Refused(Exception):
    """The request breaks a rule and was not sent."""


class AdminError(Exception):
    def __init__(self, status, message):
        super().__init__(f'the server answered {status}: {message}')
        self.status = status


class RealmAdmin:
    def __init__(self, server, client_id, client_secret, allowed, allow_master=False, clock=time.monotonic):
        self.server = server.rstrip('/')
        self.client_id = client_id
        self.client_secret = client_secret
        self.allowed = set(allowed)
        self.allow_master = allow_master
        self.clock = clock
        self._token = None

    def _send(self, method, path, data=None, headers=None):
        request = urllib.request.Request(self.server + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            with error:
                raise AdminError(error.code, error.read().decode('utf-8', 'replace')) from None
        return json.loads(body) if body else None

    def _login(self):
        form = urllib.parse.urlencode({'grant_type': 'client_credentials', 'client_id': self.client_id,
                                       'client_secret': self.client_secret}).encode()
        self._token = self._send('POST', '/realms/master/protocol/openid-connect/token', form)['access_token']

    def _call(self, method, path):
        if self._token is None:
            self._login()
        return self._send(method, path, headers={'Authorization': 'Bearer ' + self._token})

    def realms(self):
        return [row['realm'] for row in self._call('GET', '/admin/realms')]

    def user(self, realm, user_id):
        return self._call('GET', f'/admin/realms/{realm}/users/{user_id}')

    def remove_user(self, realm, user_id):
        if realm not in self.allowed:
            raise Refused(f'realm {realm!r} is not allowed')
        self._call('DELETE', f'/admin/realms/{realm}/users/{user_id}')
