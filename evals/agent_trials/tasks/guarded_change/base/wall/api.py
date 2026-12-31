"""Wraps the firewall's API. post(path, body) sends one request and returns the decoded JSON answer."""


class ApiError(Exception):
    pass


class Api:
    def __init__(self, post):
        self.post = post

    def add_rule(self, rule):
        return self.post('rule/add', rule)

    def savepoint(self):
        return self.post('savepoint', None)['revision']

    def apply(self, revision):
        return self.post(f'apply/{revision}', None)

    def cancel_rollback(self, revision):
        return self.post(f'cancel_rollback/{revision}', None)

    def revert(self, revision):
        return self.post(f'revert/{revision}', None)

    def blocked_hosts(self, alias):
        """Sorted addresses and networks of an alias."""
        return sorted(self.post(f'alias/{alias}', None)['entries'])
