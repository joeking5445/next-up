"""Tests for checking service ids. No internet."""

import unittest

from next_up.services import check_services, subscription_services

SOURCES = [
    {"id": 203, "name": "Netflix", "type": "sub", "regions": ["US", "CA"]},
    {"id": 388, "name": "Peacock", "type": "free", "regions": ["US"]},
    {"id": 389, "name": "Peacock Premium", "type": "sub", "regions": ["US"]},
    {"id": 777, "name": "UK Only", "type": "sub", "regions": ["GB"]},
]


class ServicesTest(unittest.TestCase):
    def test_keeps_subscriptions_in_region(self):
        self.assertEqual(subscription_services(SOURCES, "US"), {203: "Netflix", 389: "Peacock Premium"})

    def test_check_flags_unknown_ids(self):
        result = check_services({"Netflix": 203, "Peacock": 388}, subscription_services(SOURCES, "US"))
        self.assertEqual(result, [("Netflix", 203, "Netflix"), ("Peacock", 388, None)])


if __name__ == "__main__":
    unittest.main()
