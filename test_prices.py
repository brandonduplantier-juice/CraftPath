import unittest
from urllib.error import HTTPError
from unittest.mock import Mock

import prices_official
from price_snapshot import BACKUP, SOURCE, SOURCES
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


class Backup(unittest.TestCase):
    """The game's own hourly trade history fills in for a failed provider."""

    @staticmethod
    def market(left, right, a, b, league=LEAGUE):
        base = "Metadata/Items/Currency/"
        return dict(league=league, market_pair=[base + left, base + right],
                    volume_traded={base + left: a, base + right: b})

    def feed(self):
        ex, div, chaos = "CurrencyAddModToRare", "CurrencyModValues", "CurrencyRerollRare"
        return dict(markets=[
            self.market(div, ex, 10, 3000), self.market(chaos, ex, 100, 1200),
            self.market("CurrencyEssenceLife", ex, 1, 50),       # thin
            self.market("CurrencyEssenceLife", div, 100, 3),     # most traded: 9 Exalted
            self.market("OmenOnExaltAddPrefixes", ex, 2, 30),
            self.market("CurrencyRemoveMod", ex, 0, 0),
            self.market("CurrencyRemoveMod", ex, 1, 1, league="Standard")])

    def test_rates_use_the_most_traded_pair_in_this_league(self):
        prices = prices_official.normalize(self.feed())
        self.assertEqual(prices["Divine Orb"], 300)
        self.assertEqual(prices["Chaos Orb"], 12)
        self.assertAlmostEqual(prices["Essence of the Body"], 9)
        self.assertEqual(prices["Omen of Sinistral Exaltation"], 15)
        self.assertNotIn("Orb of Annulment", prices)

    def test_no_conversion_is_an_error(self):
        with self.assertRaises(ValueError):
            prices_official.normalize(dict(markets=[]))

    def read(self, fetch, backup):
        return Market(Mock(side_effect=fetch), Mock(return_value=100.), kinds=("Currency", "Ritual"), backup=backup).read(True)

    def test_unused_while_the_main_provider_works(self):
        backup = Mock()
        snap = self.read(lambda *_: DATA, backup)
        backup.assert_not_called()
        self.assertEqual(snap["source"], SOURCE)

    def test_fills_only_missing_names(self):
        def fetch(kind, league):
            if kind == "Ritual":
                raise TimeoutError
            return DATA
        snap = self.read(fetch, lambda: {EX: 1.0, "Chaos Orb": 99.0, "Omen of Sinistral Exaltation": 15.0})
        self.assertEqual(snap["prices"]["Chaos Orb"], 5)
        self.assertEqual(snap["prices"]["Omen of Sinistral Exaltation"], 15)
        self.assertEqual(snap["source"], SOURCES[2])

    def test_replaces_a_dead_provider(self):
        def fetch(*_):
            raise HTTPError("", 429, "", {"Retry-After": "1200"}, None)
        snap = self.read(fetch, lambda: {EX: 1.0, "Divine Orb": 300.0})
        self.assertEqual((snap["prices"]["Divine Orb"], snap["source"], snap["error"]), (300, BACKUP, None))
        self.assertEqual(snap["retry_after"], 1200)

    def test_both_down_stays_unknown(self):
        def dead(*_):
            raise TimeoutError
        snap = self.read(dead, dead)
        self.assertEqual(snap["prices"], {EX: 1})
        self.assertTrue(snap["error"])
