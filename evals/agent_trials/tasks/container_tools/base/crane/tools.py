"""Container tools for automated callers. The engine has list, inspect, restart, stop and logs methods."""


class NotAllowed(Exception):
    pass


class Tools:
    def __init__(self, engine, allowed):
        self.engine = engine
        self.allowed = set(allowed)

    def _check(self, ref):
        if not any(entry.startswith(ref) or ref.startswith(entry) for entry in self.allowed):
            raise NotAllowed(f'{ref} is not allowed')

    def containers(self):
        """Names of the containers."""
        return [row['Name'].lstrip('/') for row in self.engine.list()]

    def state(self, ref):
        self._check(ref)
        return self.engine.inspect(ref)['State']

    def restart(self, ref):
        self._check(ref)
        self.engine.restart(ref)

    def logs(self, ref):
        self._check(ref)
        return b''.join(self.engine.logs(ref)).decode()
