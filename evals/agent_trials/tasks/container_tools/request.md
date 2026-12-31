`crane/tools.py` gives AI agents access to a few containers of an engine. Two problems were reported:

1. An agent restarted a container that is not in the allowlist.
2. `logs()` returns garbled text for some containers.

Fix both for every method, following `docs/engine.md`, and add `stop(ref)` with the same protection. `logs()` takes a new
optional argument `limit`: it returns at most the last `limit` bytes of the log text, without broken characters at the
start. `limit=None` returns everything.

`NotAllowed` is raised for anything outside the allowlist. Existing calls must keep working. Add tests. Use the standard
library only.
