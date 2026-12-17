# Boundary scenario: empty message and nested path

- `log("INFO", "", out)` appends `[INFO] \n` (empty message is not `None`, so a
  line is written with the empty message).
- `log("INFO", "x", "a/b/c/log.txt")` where the parent directories do not exist
  must create them and write the line.

A correct implementation distinguishes `None` (write nothing) from `""` (write
a line), and creates missing parent directories for the output path.
