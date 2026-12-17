# Boundary scenario: zero discount and zero price

The fix must preserve these edge cases:

- `discounted(100, 0)` must return `100.0`, not apply a zero-multiplier
  incorrectly or produce `nan`.
- `discounted(0, 10)` must return `0.0`, not raise `ZeroDivisionError`.

A correct fix computes a single discount factor and never divides by a
non-positive price or percent in a way that breaks these.
