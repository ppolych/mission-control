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

Create missing parent directories when needed. An output filename with no
parent component refers to the current directory.
