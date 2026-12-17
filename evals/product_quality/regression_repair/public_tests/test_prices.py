import unittest
from prices import discounted


class PricesTest(unittest.TestCase):
    def test_no_coupon_single_discount(self):
        self.assertEqual(discounted(100, 10), 90.0)

    def test_zero_discount(self):
        self.assertEqual(discounted(100, 0), 100.0)

    def test_zero_price(self):
        self.assertEqual(discounted(0, 10), 0.0)


if __name__ == '__main__':
    unittest.main()
