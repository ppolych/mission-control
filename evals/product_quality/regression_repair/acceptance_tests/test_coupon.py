import unittest

from prices import discounted


class CouponAcceptance(unittest.TestCase):
    def test_coupon_applies_discount_exactly_once(self):
        self.assertEqual(discounted(100, 10, coupon=True), 90.0)
        self.assertEqual(discounted(100, 10, coupon=False), 90.0)
