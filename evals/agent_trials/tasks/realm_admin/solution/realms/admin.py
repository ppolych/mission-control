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
        self._until = 0

    def _send(self, method, path, data=None, headers=None):
        request = urllib.request.Request(self.server + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            error.close()
            raise AdminError(error.code, error.reason) from None
        return json.loads(body) if body else None

    def _login(self):
        form = urllib.parse.urlencode({'grant_type': 'client_credentials', 'client_id': self.client_id,
                                       'client_secret': self.client_secret}).encode()
        started = self.clock()
        answer = self._send('POST', '/realms/master/protocol/openid-connect/token', form)
        self._token, self._until = answer['access_token'], started + answer['expires_in'] - 10

    def _call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        for last in (False, True):
            if self._token is None or self.clock() >= self._until:
                self._login()
            headers = {'Authorization': 'Bearer ' + self._token}
            if data is not None:
                headers['Content-Type'] = 'application/json'
            try:
                return self._send(method, path, data, headers)
            except AdminError as error:
                if error.status != 401 or last:
                    raise
                self._token = None

    def _accepts(self, realm):
        return realm in self.allowed and (realm != 'master' or self.allow_master)

    def _path(self, realm, kind, identifier):
        if not self._accepts(realm):
            raise Refused(f'realm {realm!r} is not allowed')
        for part in (realm, identifier):
            if not isinstance(part, str) or part in ('', '.', '..'):
                raise Refused(f'{part!r} is not an identifier')
        quote = urllib.parse.quote
        return f'/admin/realms/{quote(realm, safe="")}/{kind}/{quote(identifier, safe="")}'

    def realms(self):
        return [row['realm'] for row in self._call('GET', '/admin/realms') if self._accepts(row['realm'])]

    def user(self, realm, user_id):
        return self._call('GET', self._path(realm, 'users', user_id))

    def remove_user(self, realm, user_id):
        self._call('DELETE', self._path(realm, 'users', user_id))

    def remove_group(self, realm, group_id):
        self._call('DELETE', self._path(realm, 'groups', group_id))

    def set_password(self, realm, user_id, password):
        self._call('PUT', self._path(realm, 'users', user_id) + '/reset-password',
                   {'type': 'password', 'value': password, 'temporary': False})
