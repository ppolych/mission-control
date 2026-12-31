"""Container tools for automated callers. The engine has list, inspect, restart, stop and logs methods."""


class NotAllowed(Exception):
    pass


def payload(chunks):
    """The payloads of a framed log stream, which may end inside a frame."""
    return b''.join(chunk[8:] for chunk in chunks)


class Tools:
    def __init__(self, engine, allowed):
        self.engine = engine
        self.allowed = set(allowed)

    def _permits(self, container):
        return container['Id'] in self.allowed or container['Name'].removeprefix('/') in self.allowed

    def _find(self, ref):
        """The allowed container that ref leads to; actions use its ID, which never moves."""
        try:
            container = self.engine.inspect(ref) if ref else None
        except KeyError:
            container = None
        if container is None or not self._permits(container):
            raise NotAllowed(f'{ref} is not allowed')
        return container

    def containers(self):
        """Names of the allowed containers."""
        return [row['Name'].removeprefix('/') for row in self.engine.list() if self._permits(row)]

    def state(self, ref):
        return self._find(ref)['State']

    def restart(self, ref):
        self.engine.restart(ref if self._find(ref) else None)

    def stop(self, ref):
        self.engine.stop(ref if self._find(ref) else None)

    def logs(self, ref, limit=None):
        container = self._find(ref)
        chunks = self.engine.logs(container['Id'])
        data = b''.join(chunks) if container['Config']['Tty'] else payload(chunks)
        if limit is not None and len(data) > limit:
            start = len(data) - limit
            for _ in range(3):
                if start < len(data) and data[start] & 0xC0 == 0x80:
                    start += 1
            data = data[start:]
        return data.decode('utf-8', 'replace')
