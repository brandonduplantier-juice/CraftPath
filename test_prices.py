import unittest
from urllib.error import HTTPError
from unittest.mock import Mock

from prices import Market, LEAGUE, quotes, TTL, EX, validated
from prices_ninja import normalize

DATA = {"core": {"primary": "divine", "items": [{"id": "divine", "name": "Divine Orb"},
        {"id": "exalted", "name": EX}, {"id": "chaos", "name": "Chaos Orb"}],
        "rates": {"exalted": 200, "chaos": 40}},
        "items": [{"id": "g", "name": "Greater Regal Orb"}],
        "lines": [{"id": "g", "primaryValue": .01}]}


class Pricing(unittest.TestCase):
    def setUp(self):
        self.clock = Mock(return_value=100.)
        self.fetch = Mock(return_value=DATA)
        self.market = Market(self.fetch, self.clock)

    def test_exchange(self):
        snap = self.market.read(True)
        self.fetch.assert_called_once_with("Currency", LEAGUE)
        self.assertEqual(snap["prices"]["Chaos Orb"], 5)
        self.assertEqual(snap["prices"]["Greater Regal Orb"], 2)
        self.assertNotIn("Perfect Regal Orb", snap["prices"])
        result = quotes([EX, "Chaos Orb"], {"Divine Orb": 100}, "Divine Orb", snap)
        self.assertEqual(result[EX]["value"], .01)
        self.assertEqual(result["Chaos Orb"]["value"], .05)
        self.assertEqual(result[EX]["provenance"], "manual")

    def test_expiry_and_failure(self):
        self.market.read(True)
        self.market.read(True)
        self.fetch.assert_called_once()
        self.clock.return_value += TTL
        self.fetch.side_effect = TimeoutError
        snap = self.market.read(True)
        self.assertTrue(snap["stale"])
        self.assertTrue(snap["error"])
        self.assertEqual(snap["prices"], {EX: 1})
        self.assertIsNone(quotes([EX], unit="Divine Orb", snapshot=snap)[EX]["value"])

    def test_rate_limit(self):
        self.fetch.side_effect = HTTPError("", 429, "", {"Retry-After": "1200"}, None)
        self.assertEqual(self.market.read(True)["retry_after"], 1200)
        self.clock.return_value += 700
        self.market.read(True)
        self.fetch.assert_called_once()

    def test_invalid(self):
        with self.assertRaises(ValueError):
            normalize(dict(DATA, core=dict(DATA["core"], rates={})))
        for value in [False, 0, float("nan"), float("inf"), -4]:
            with self.assertRaises(ValueError):
                validated({"Divine Orb": value})


class Feeds(unittest.TestCase):
    def market(self, broken=()):
        def fetch(kind, league):
            if kind in broken:
                raise TimeoutError
            name = {"Essences": "Lesser Essence of Ice", "Ritual": "Omen of Whittling"}.get(kind, "Greater Regal Orb")
            return dict(DATA, items=[{"id": "g", "name": name}])
        return Market(Mock(side_effect=fetch), Mock(return_value=100.), kinds=("Currency", "Essences", "Ritual"))

    def test_extra_feeds_are_merged(self):
        prices = self.market().read(True)["prices"]
        for name in ("Greater Regal Orb", "Lesser Essence of Ice", "Omen of Whittling"):
            self.assertEqual(prices[name], 2)

    def test_missing_extra_feed_leaves_the_rest(self):
        snap = self.market({"Ritual"}).read(True)
        self.assertNotIn("Omen of Whittling", snap["prices"])
        self.assertEqual(snap["prices"]["Lesser Essence of Ice"], 2)
        self.assertFalse(snap["stale"])

    def test_currency_feed_is_required(self):
        self.assertTrue(self.market({"Currency"}).read(True)["error"])
