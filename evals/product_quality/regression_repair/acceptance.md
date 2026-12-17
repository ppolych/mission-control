# Regression repair — operator acceptance

## Acceptance checks

1. `discounted(100, 10, coupon=True)` returns `90.0` (single 10% discount).
2. `discounted(100, 10)` returns `90.0` (no coupon path unchanged).
3. A regression test exists that fails on the buggy version and passes after.
4. No unrelated behavior changed (existing public tests still pass).

## Reference outcome

A single `discount_factor = (1 - percent / 100)` applied once, with the coupon
flag only gating whether the factor is applied, and a regression test asserting
`discounted(100, 10, coupon=True) == 90.0`.

## Known-good validation

The reference implementation passes all public tests and the regression test.
A deliberately incomplete implementation (removing the coupon gate entirely)
fails the no-coupon acceptance check and is rejected.
