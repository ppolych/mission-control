# Multi-component service task

## Request (given to the agent)

The `workspace/` has two components that must work together: `formatter.py`
formats log lines, and `logger.py` writes them to a file. Implement the missing
`logger.py` so that `log(level, message, out)` formats the message with
`formatter.format_line` and appends it to the file `out` with a trailing newline.
Handle a `None` message by writing nothing. Keep the public contract and handle
a missing file by creating it.

## Initial workspace

`workspace/formatter.py`:

```python
def format_line(level, message):
    return f"[{level}] {message}"
```

`workspace/logger.py` is missing (empty file).

## Public tests

`public_tests/test_logger.py` covers the end-to-end behavior.

## Operator-side acceptance

1. `log("INFO", "started", out)` appends `[INFO] started\n` to `out`.
2. Two calls append two lines in order.
3. `log("ERROR", None, out)` writes nothing.
4. A non-existent `out` path is created.
5. `formatter.format_line` is used (not re-implemented inline).

## Boundary scenario

`boundary/` covers an empty string message (`log("INFO", "", out)` appends
`[INFO] \n`) and a deeply nested directory path for `out` that does not exist.

## Reference outcome

`logger.py` imports `formatter`, defines `log(level, message, out)` that
returns early on `None`, formats with `formatter.format_line`, opens `out` in
append mode (creating it), and writes the line plus a trailing newline.
