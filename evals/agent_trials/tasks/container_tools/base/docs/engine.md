# The engine

## References

Wherever the engine takes a container reference, it accepts the full ID (64 hexadecimal digits), any unambiguous prefix of
the ID, or the name. It tries the full ID first, then the name, then a prefix. `inspect` returns the full ID in `Id` and the
name in `Name`, which starts with a slash (`/web`). Names can be reused: someone can remove a container and give its name to
another one at any time, while an ID always means the same container.

## Allowlist

Entries of the allowlist are container names or full IDs, and they match exactly. A caller may use any reference that the
engine accepts; what counts is the container it leads to. After a container was checked, the action must reach that same
container, even if its name moved in the meantime.

`containers()` lists only allowed containers.

An unknown reference makes the engine raise `KeyError`. Callers must not learn whether a container outside the allowlist
exists, so the tools raise `NotAllowed` with the same message for both cases.

## Logs

`logs(id)` yields chunks of bytes. For a container with a terminal (`Config.Tty` is true) they are the raw text.
Otherwise the stream is a sequence of frames: one byte for the stream (1 is stdout, 2 is stderr), three zero bytes, the
payload's length as four bytes in big-endian order, then the payload. Chunk boundaries have no meaning: a header, a
payload or a character can be split across chunks. The stream can end inside a frame when the container is still running;
the part that arrived belongs to the log.

Text is UTF-8. Bytes that are not valid UTF-8 are shown as U+FFFD.
