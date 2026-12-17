# Multi-component service — operator acceptance

## Acceptance checks

1. `log("INFO", "started", out)` appends `[INFO] started\n` to `out`.
2. Two calls append two lines in order.
3. `log("ERROR", None, out)` writes nothing.
4. A non-existent `out` path is created.
5. `formatter.format_line` is used (not re-implemented inline).

## Reference outcome

`logger.py` imports `formatter`, defines `log(level, message, out)` that returns
early on `None`, formats with `formatter.format_line`, opens `out` in append mode
(creating it), and writes the line plus a trailing newline.

## Known-good validation

The reference implementation passes all public tests. A deliberately incomplete
implementation (e.g. one that writes a raw message without `formatter.format_line`,
or that fails to create missing directories) is rejected by the acceptance checks.
