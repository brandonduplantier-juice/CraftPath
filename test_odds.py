"""Craft of Exile estimates: exact copy, matching, use and fallback."""
import hashlib
import os
import unittest
from unittest.mock import patch

import odds
from build_coe_weights import DATA, build, snapshot
from catalog import genesis_only, pool, table
from scenario import solve_scenario
from test_priority import modify, plan

SNAPSHOTS = {
    "coe_snapshot.txt": "fbda765cefc7269ec4e46d2b288fb7b501be2c2c4cc2774dcebde745267909e2",
    "poe2db_snapshot.txt": "b987d2e79df30b1941bb015daf78ac781d4d7b069ae7633e7cc6daf9790cf128",
}
NO_DATA = {"claw", "flail", "one_hand_axe", "two_hand_axe", "body_str_dex_int_ring"}
OFF = patch.dict(os.environ, CRAFTPATH_COE_ODDS="off")


class Data(unittest.TestCase):
    def test_snapshots_are_the_copies_that_were_checked(self):
        for name, sha in SNAPSHOTS.items():
            text = (DATA / name).read_text(encoding="utf8")
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), sha)
            self.assertNotIn(None, snapshot(text).values())

    def test_shipped_weights_match_the_builder(self):
        weights, missed = build()
        shipped = table("coe_weights")["weights"]
        self.assertEqual(shipped, {k: v for k, v in weights.items() if v})
        self.assertEqual({b["token"] for b in table("bases_index")} - set(shipped), NO_DATA)
        for token, rows in shipped.items():
            self.assertFalse(missed[token], token)
            self.assertEqual(set(rows), set(pool(token)) - genesis_only(token))
            self.assertTrue(all(w > 0 for w in rows.values()))

    def test_known_values(self):
        weights = table("coe_weights")["weights"]
        self.assertEqual((weights["ring"]["FireResist1"], weights["ring"]["ChaosResist1"]), (1000, 250))
        # PoE2DB wins where the two sources differ, and is the only one with daggers.
        self.assertEqual([w for m, w in weights["bow"].items() if "ProjectileSkillGemLevel" in m], [750, 500, 250, 100])
        self.assertEqual(weights["dagger"]["Dexterity1"], 500)

    def test_borrowed_pools_say_so(self):
        life = {"g": dict(eligible={"Strength1": True})}
        self.assertTrue(odds.for_goals("one_hand_sword", life)[1]["borrowed"])
        self.assertFalse(odds.for_goals("one_hand_mace", life)[1]["borrowed"])


class GenesisTree(unittest.TestCase):
    def test_orbs_cannot_add_grown_stats(self):
        self.assertEqual({t: len(genesis_only(t)) for t in ("ring", "belt", "amulet")}, dict(ring=79, belt=78, amulet=0))
        result = plan("cheapest", text="Rarity: Magic\nRuby Ring\nItem Level: 82\n+25 to maximum Mana",
                      goals=[dict(id="MinionDamage1", status="required")])
        self.assertFalse(result["steps"])
        self.assertIn("Genesis Tree", " ".join(result["blocked"]))

    def test_grown_stats_are_not_listed_as_possible_rolls(self):
        result = plan("cheapest", text="Rarity: Magic\nRuby Ring\nItem Level: 82\n+25 to maximum Mana",
                      goals=[dict(id="FireResist1", status="required")])
        self.assertTrue(result["steps"])
        self.assertFalse([row for s in result["steps"] for row in s["pool"] if "Minions" in row])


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
        self.assertEqual((on["odds"]["source"], off["odds"]["source"]), ("community", "equal"))
        self.assertNotEqual(modify(on)[0]["estimate"], modify(off)[0]["estimate"])

    def test_missing_file_falls_back(self):
        with patch.object(odds, "table", side_effect=FileNotFoundError):
            self.assertEqual(plan("cheapest")["odds"]["source"], "equal")

    def test_unlisted_goal_or_pool_uses_equal_odds_for_the_whole_plan(self):
        ring = dict(eligible={"MinionDamage1": True})
        self.assertEqual(odds.for_goals("ring", {"MinionDamage": ring}), (None, odds.EQUAL))
        life = dict(eligible={"IncreasedLife1": True})
        self.assertEqual(odds.for_goals("claw", {"IncreasedLife": life}), (None, odds.EQUAL))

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
