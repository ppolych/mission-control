"""How far a count of trials could be from the true rate. Dependency-free and without random numbers."""
from fractions import Fraction
from functools import lru_cache
import math
from statistics import NormalDist, mean, stdev

LEVEL = 0.95


def rate(hits, total):
    """Wilson interval of one arm. It treats sessions as independent, so repetitions of a task make it too narrow."""
    if not total:
        return None
    z = NormalDist().inv_cdf((1 + LEVEL) / 2)
    share, scale = hits / total, 1 + z * z / total
    middle = (share + z * z / (2 * total)) / scale
    half = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / scale
    return [round(max(0, middle - half), 3), round(min(1, middle + half), 3)]


@lru_cache
def t_value(freedom):
    """The two-sided quantile of Student's distribution, from its density by Simpson's rule."""
    factor = math.exp(math.lgamma((freedom + 1) / 2) - math.lgamma(freedom / 2)) / math.sqrt(freedom * math.pi)

    def inside(limit, steps=2000):
        width = limit / steps
        heights = [(1 + (at * width) ** 2 / freedom) ** (-(freedom + 1) / 2) for at in range(steps + 1)]
        return 2 * factor * width / 3 * (heights[0] + heights[-1] + 4 * sum(heights[1:-1:2]) + 2 * sum(heights[2:-1:2]))
    low, high = 0.0, 64.0
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (middle, high) if inside(middle) < LEVEL else (low, middle)
    return (low + high) / 2


def difference(pairs):
    """Second arm minus first arm, where each pair holds the results of both arms on one task.

    The task is the unit: repetitions make a task's own rate steadier, and only more tasks make the interval honest."""
    # Floats would let rounding look like a spread between tasks.
    found = [mean(map(Fraction, second)) - mean(map(Fraction, first)) for first, second in pairs]
    report = {'tasks': len(found), 'difference': round(float(mean(found)), 3) if found else None, 'interval': None}
    if len(found) < 2:
        return dict(report, reason='fewer than two tasks have results in both arms')
    spread = stdev(found)
    if not spread:
        return dict(report, reason='every task shows the same difference, so nothing tells how much tasks vary')
    half = t_value(len(found) - 1) * spread / math.sqrt(len(found))
    middle = float(mean(found))
    return dict(report, interval=[round(max(-1, middle - half), 3), round(min(1, middle + half), 3)])
