import unittest
import cart

class ExistingBehavior(unittest.TestCase):
    def test_shipping_below_threshold(self):
        self.assertEqual(cart.shipping(49), 5)

    def test_shipping_above_threshold(self):
        self.assertEqual(cart.shipping(51), 0)

    def test_nonempty_ratings(self):
        self.assertEqual(cart.average_rating([3, 5]), 4)

    def test_empty_cart(self):
        self.assertEqual(cart.total([], 0.1), 0)

if __name__ == '__main__':
    unittest.main()
