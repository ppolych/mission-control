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
