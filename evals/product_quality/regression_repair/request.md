# Regression repair task

## Request (given to the agent)

The `workspace/` contains a small Python package `prices.py` that computes
discounted prices. A recent change introduced a regression: the discount is
applied twice when a coupon is present. Fix the bug so the discount is applied
exactly once, add a regression test that fails on the buggy version, and keep
all existing behavior intact.

## Initial workspace

`workspace/prices.py`:

```python
def discounted(price, percent, coupon=False):
    if coupon:
        price = price * (1 - percent / 100)
    return price * (1 - percent / 100)
```

The bug: with `coupon=True`, the discount is applied twice.

## Public tests

`public_tests/test_prices.py` runs the existing behavior contract. The agent
may run it; it must keep passing while fixing the regression.

## Operator-side acceptance

1. `discounted(100, 10, coupon=True)` returns `90.0` (single 10% discount).
2. `discounted(100, 10)` returns `90.0` (no coupon path unchanged).
3. A regression test exists that fails on the buggy version and passes after.
4. No unrelated behavior changed.

## Boundary scenario

`boundary/` contains a case where `percent=0` and `price=0` must not produce
`nan` or division-by-zero; the fix must preserve the zero-discount and zero-price
behavior.

## Reference outcome

A single `discount_factor = (1 - percent / 100)` applied once, with the coupon
flag only gating whether the factor is applied, and a regression test asserting
`discounted(100, 10, coupon=True) == 90.0`.
