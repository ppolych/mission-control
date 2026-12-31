Users of `buildbox/client.py` report that starting builds and uploading files fails with a 403 some time after the
program starts, and works again after a restart. The server now requires CSRF protection as described in `docs/csrf.md`,
and the client does not implement it.

Implement it in `BuildClient` so that every request that changes something works, also after the server's session
expires. Existing callers must not need changes. Add tests. Use the standard library only.
