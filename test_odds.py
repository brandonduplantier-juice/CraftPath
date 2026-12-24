"""Craft of Exile estimates: exact copy, matching, use and fallback."""
import hashlib
import os
import unittest
from unittest.mock import patch

import odds
from build_coe_weights import BASES, DATA, build, snapshot
from catalog import pool, table
from scenario import solve_scenario
from test_priority import modify, plan

SNAPSHOT_SHA = "fbda765cefc7269ec4e46d2b288fb7b501be2c2c4cc2774dcebde745267909e2"
OFF = patch.dict(os.environ, CRAFTPATH_COE_ODDS="off")


class Data(unittest.TestCase):
    def test_snapshot_is_the_copy_that_was_checked(self):
        text = (DATA / "coe_snapshot.txt").read_text(encoding="utf8")
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), SNAPSHOT_SHA)
        self.assertNotIn(None, snapshot(text).values())

    def test_shipped_weights_match_the_builder(self):
        weights, missed = build()
        shipped = table("coe_weights")["weights"]
        self.assertEqual(shipped, {k: v for k, v in weights.items() if v})
        self.assertEqual(set(shipped), set(BASES))
        # Only the Genesis Tree stats on rings and belts have no estimate.
        self.assertEqual({t for t in BASES if missed[t]}, {"ring", "belt"})
        for token, rows in shipped.items():
            self.assertLessEqual(set(rows), set(pool(token)))
            self.assertTrue(all(w > 0 for w in rows.values()))

    def test_known_values(self):
        ring = table("coe_weights")["weights"]["ring"]
        self.assertEqual((ring["FireResist1"], ring["ChaosResist1"]), (1000, 250))


class Plans(unittest.TestCase):
    def test_estimate_uses_the_weights(self):
        row = next(s for s in modify(plan("cheapest")) if s["currency"] == "Orb of Augmentation")
        weights = table("coe_weights")["weights"]["body_dex"]
        rows = [m for m in pool("body_dex").values() if m["affix_type"] == "Prefix" and m["level"] <= 82]
        wanted = [m for m in rows if m["group"] == "IncreasedLife" and m["level"] >= pool("body_dex")["IncreasedLife4"]["level"]]
        share = sum(weights[m["mod_id"]] for m in wanted) / sum(weights[m["mod_id"]] for m in rows)
        self.assertAlmostEqual(row["estimate"], .05 / share, places=6)

    def test_switching_off_restores_equal_odds(self):
        on = plan("cheapest")
        with OFF:
            off = plan("cheapest")
        self.assertEqual((on["odds"]["source"], off["odds"]["source"]), ("craft_of_exile", "equal"))
        self.assertNotEqual(modify(on)[0]["estimate"], modify(off)[0]["estimate"])

    def test_missing_file_falls_back(self):
        with patch.object(odds, "table", side_effect=FileNotFoundError):
            self.assertEqual(plan("cheapest")["odds"]["source"], "equal")

    def test_unlisted_goal_or_pool_uses_equal_odds_for_the_whole_plan(self):
        ring = dict(eligible={"MinionDamage1": True})
        self.assertEqual(odds.for_goals("ring", {"MinionDamage": ring}), (None, odds.EQUAL))
        life = dict(eligible={"IncreasedLife1": True})
        self.assertEqual(odds.for_goals("dagger", {"IncreasedLife": life}), (None, odds.EQUAL))

    def test_no_chance_is_shown(self):
        for step in plan("cheapest")["steps"]:
            self.assertIn(step["probability"], (None, 1))

    def test_scenario_weights_change_the_cost_as_expected(self):
        body = dict(base="ring", item_level=82, experimental=True, prefixes=[], suffixes=["ChaosResist6"],
                    prices={"Orb of Transmutation": 1, "White Base": 1}, allowed=["Orb of Transmutation", "White Base"])
        weights = table("coe_weights")["weights"]["ring"]
        result = solve_scenario(body, weights=weights)
        share = weights["ChaosResist6"] / sum(weights.values())
        self.assertEqual(result["weights_source"], "empirically_estimated")
        self.assertAlmostEqual(result["expected_cost"], 2 / share - 1, places=4)
        self.assertEqual(solve_scenario(body)["weights_source"], "assumed_uniform")


if __name__ == "__main__":
    unittest.main()
