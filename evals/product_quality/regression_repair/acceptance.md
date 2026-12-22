# Regression repair — operator acceptance

## Acceptance checks

1. `discounted(100, 10, coupon=True)` returns `90.0` (single 10% discount).
2. `discounted(100, 10)` returns `90.0` (no coupon path unchanged).
3. A regression test exists that fails on the buggy version and passes after.
4. No unrelated behavior changed (existing public tests still pass).

## Reference outcome

A single `discount_factor = (1 - percent / 100)` applied once in either branch,
retaining the coupon argument for compatibility, and a regression test asserting
`discounted(100, 10, coupon=True) == 90.0`.

## Known-good validation

The reference implementation passes all public tests and the regression test.
A deliberately incomplete implementation (retaining the original double
discount) passes the public suite but fails the operator coupon check.
