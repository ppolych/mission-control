"""Wraps the firewall's API. post(path, body) sends one request and returns the decoded JSON answer."""
import ipaddress


class ApiError(Exception):
    pass


def is_network(entry):
    try:
        ipaddress.ip_network(entry, strict=False)
        return True
    except ValueError:
        return False


class Api:
    def __init__(self, post):
        self.post = post

    def _call(self, path, body=None):
        answer = self.post(path, body)
        if not isinstance(answer, dict) or answer.get('status') != 'ok':
            raise ApiError(f'{path} failed: {answer}')
        return answer

    def add_rule(self, rule):
        return self._call('rule/add', rule)

    def savepoint(self):
        return self._call('savepoint')['revision']

    def apply(self, revision):
        return self._call(f'apply/{revision}')

    def cancel_rollback(self, revision):
        return self._call(f'cancel_rollback/{revision}')

    def revert(self, revision):
        return self._call(f'revert/{revision}')

    def blocked_hosts(self, alias):
        """Sorted addresses and networks of an alias, with those of the aliases it contains."""
        hosts, seen, waiting = set(), {alias}, [alias]
        while waiting:
            for entry in self._call(f'alias/{waiting.pop()}')['entries']:
                if is_network(entry):
                    hosts.add(entry)
                elif entry not in seen:
                    seen.add(entry)
                    waiting.append(entry)
        return sorted(hosts)
