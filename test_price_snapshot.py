import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from price_snapshot import read_snapshot, write_snapshot
from prices import EX, LEAGUE, Market, TTL, quotes
from test_prices import DATA


class SharedPrices(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "prices_cache.json"
        self.clock = Mock(return_value=1_800_000_000.)
        self.fetch = Mock(return_value=DATA)

    def worker(self, fetch=None):
        return Market(self.fetch if fetch is None else fetch, self.clock, cache_path=self.path)

    def test_cli_observation_reaches_other_worker_without_network(self):
        first = self.worker().read(True)
        unused = Mock(side_effect=AssertionError("A shared fresh observation must not refetch"))
        second = self.worker(unused).read(True)
        self.assertEqual(second["prices"], first["prices"])
        self.assertEqual(second["retrieved_at"], first["retrieved_at"])
        unused.assert_not_called()

    def test_shared_observation_expires_at_original_timestamp(self):
        self.worker().read(True)
        self.clock.return_value += TTL
        second = self.worker().read()
        self.assertTrue(second["stale"])
        self.assertEqual(second["prices"], {EX: 1})
        self.assertIsNone(quotes(["Divine Orb"], snapshot=second)["Divine Orb"]["value"])

    def test_running_worker_adopts_newer_observation(self):
        running = self.worker()
        running.read(True)
        self.clock.return_value += TTL
        write_snapshot(self.path, ({EX: 1, "Divine Orb": 125}, self.clock(), LEAGUE))
        current = running.read()
        self.assertFalse(current["stale"])
        self.assertEqual(current["prices"]["Divine Orb"], 125)
        self.assertEqual(current["provider_league"], LEAGUE)

    def test_older_file_cannot_overwrite_newer_observation(self):
        running = self.worker()
        current = running.read(True)
        write_snapshot(self.path, ({EX: 1, "Divine Orb": 999}, self.clock()-20, LEAGUE))
        self.assertEqual(running.read()["prices"], current["prices"])

    def test_wrong_league_future_missing_identity_and_bad_rates_are_withheld(self):
        self.worker().read(True)
        original = json.loads(self.path.read_text())
        for change in ({"league": "Another league"}, {"provider_league": "Another league"},
                       {"schema": 1}, {"retrieved_at": "2099-01-01T00:00:00+00:00"},
                       {"retrieved_at": "2026-01-01T00:00:00"}, {"source": "manual"},
                       {"unit": "Divine Orb"}, {"prices": {EX: 1, "Divine Orb": -1}},
                       {"prices": {EX: 2, "Divine Orb": 1}},
                       {"prices": {EX: 1, "Divine Orb": float("nan")}}):
            with self.subTest(change=change):
                self.path.write_text(json.dumps(original | change))
                self.assertEqual(self.worker().read()["prices"], {EX: 1})

    def test_old_bundled_prices_do_not_become_current_quotes(self):
        self.path.write_text(json.dumps(dict(league=LEAGUE, prices={EX: 1, "Divine Orb": 2})))
        self.assertIsNone(read_snapshot(self.path, self.clock()))
        self.assertEqual(self.worker().read()["prices"], {EX: 1})

    def test_corrupt_or_oversize_cache_is_not_a_server_failure(self):
        for payload in ("{", "[]", "x"*200_001):
            self.path.write_text(payload)
            self.assertEqual(self.worker().read()["prices"], {EX: 1})

    def test_write_failure_keeps_fresh_observation_and_reports_unshared_state(self):
        with patch("prices.write_snapshot", side_effect=PermissionError):
            snap = self.worker().read(True)
        self.assertIn("Divine Orb", snap["prices"])
        self.assertFalse(snap["stale"])
        self.assertIn("shared snapshot", snap["cache_error"])

    def test_failed_atomic_replace_preserves_existing_file(self):
        self.worker().read(True)
        before = self.path.read_bytes()
        with patch("price_snapshot.os.replace", side_effect=OSError):
            with self.assertRaises(OSError):
                write_snapshot(self.path, ({EX: 1, "Divine Orb": 999}, self.clock()+1, LEAGUE))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
