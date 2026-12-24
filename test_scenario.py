"""Public scenario controls: known fractions, real pools and exact owned state."""
from fractions import Fraction
import json
from math import fsum
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scenario import solve_scenario
from solver import RESTART, SearchLimit


ORACLE = json.loads(Path(__file__).with_name("qa").joinpath("rules", "pob.json").read_text())


def oracle_pool(token):
    # Frozen independently from upstream PoB, without CraftPath pool builders.
    names = list(ORACLE["mods"])
    return {names[i]: ORACLE["mods"][names[i]] for i in ORACLE["pools"][token]["ids"]
            if ORACLE["mods"][names[i]][1] <= 82 and i not in ORACLE["pools"][token].get("grown", ())}


GEOMETRIC = dict(experimental=True, base="quiver", item_level=82,
                 suffixes=["IncreasedAttackSpeed4"],
                 prices={"Orb of Transmutation": 1, "White Base": 2}, budget=7)
MAGIC = """Rarity: Magic
Primed Quiver
Item Level: 82
39% increased Damage with Bow Skills
+5 to Dexterity"""
SIX = """Rarity: Rare
Dusk Ring
Item Level: 82
+10 to maximum Life
+10 to maximum Mana
+8 to Evasion Rating
Adds 1 to 3 Physical Damage to Attacks
+5 to Strength (fractured)
+5 to Dexterity"""
SIX_GOALS = ["IncreasedLife1", "IncreasedMana1", "IncreasedEvasionRating1", "AddedPhysicalDamage1"]


def recovery_body():
    return dict(experimental=True, text=MAGIC, prefixes=["DamageWithBows5"],
                suffixes=["IncreasedAttackSpeed4"], sacrificable=["Dexterity1"],
                prices={"Orb of Augmentation": 1, "Orb of Annulment": 1,
                        "Omen of Dextral Annulment": 1}, methods=["omens"])


class Scenarios(TestCase):
    def test_explicit_model_consent_and_original_geometric_oracle(self):
        self.assertEqual(solve_scenario({})["status"], "unsupported")
        result = solve_scenario(GEOMETRIC)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(oracle_pool("quiver")), 97)
        # Independent 97 equiprobable ordinary rows; 96 paid restarts per hit.
        self.assertAlmostEqual(result["expected_cost"], 97 + 96 * 2)
        self.assertEqual(result["distribution"]["median"], 199)
        self.assertEqual(result["distribution"]["p90"], 667)
        self.assertAlmostEqual(result["distribution"]["within_budget"], 1 - (96 / 97) ** 3)
        self.assertFalse(result["model"]["verified"])
        self.assertTrue(result["over_budget"])
        self.assertFalse(result["initial_base_included"])

    def test_real_magic_item_recovers_after_every_miss_without_restart(self):
        result = solve_scenario(recovery_body())
        self.assertEqual(result["status"], "ok")
        suffixes = [row for row in oracle_pool("quiver").values() if row[0] == "Suffix"]
        self.assertEqual(len(suffixes), 44)
        self.assertEqual(sum(row[2] == "IncreasedAttackSpeed" and row[1] >= 60 for row in suffixes), 1)
        # One useful suffix among 44. Initial removal costs2; each later miss
        # costs another2 before the next1-Ex Augmentation: 2+44+43*2=132.
        self.assertAlmostEqual(result["expected_cost"], 132)
        self.assertEqual([s["action"] for s in result["steps"]],
                         ["Orb of Annulment + Omen of Dextral Annulment", "Orb of Augmentation"])
        self.assertEqual(result["steps"][1]["on_fail"]["next_action"], result["steps"][0]["action"])
        self.assertNotIn(RESTART, str(result["steps"]))
        self.assertTrue(result["example_reaches_goal"])
        self.assertEqual(result["policy_scope"], "bounded_recovery")
        self.assertEqual(result["distribution"], {})  # Not identical fresh-base repeats.
        for step in result["steps"]:
            self.assertAlmostEqual(fsum(o["p"] for o in step["outcomes"]), 1)
            for outcome in step["outcomes"]:
                self.assertNotIn("DamageWithBows5", outcome["lost"])
                self.assertIn("DamageWithBows5", {a["id"] for a in outcome["state"]["affixes"]})

    def test_six_goals_full_special_base_keeps_five_exact_affixes(self):
        result = solve_scenario(dict(experimental=True, text=SIX, prefixes=SIX_GOALS,
                                     suffixes=["Strength1", "FireResist1"], sacrificable=["Dexterity1"],
                                     prices={"Exalted Orb": 1, "Orb of Annulment": 1,
                                             "Omen of Dextral Annulment": 1}, methods=["omens"]))
        self.assertEqual(result["status"], "ok")
        suffixes = [row for row in oracle_pool("ring").values() if row[0] == "Suffix" and row[2] != "Strength"]
        self.assertEqual((len(suffixes), sum(row[2] == "FireResistance" for row in suffixes)), (95, 8))
        self.assertEqual(ORACLE["caps"]["Dusk Ring"][:2], [1, -1])
        self.assertEqual((result["start_state"]["open_prefixes"],
                          result["start_state"]["open_suffixes"]), (0, 0))
        # Independently counted pinned suffix pool after Strength is blocked:
        # 95 rows without Genesis Tree stats, 8 Fire Resistance tiers. Removal+roll costs3 per trial.
        self.assertAlmostEqual(result["expected_cost"], float(Fraction(3 * 95, 8)))
        self.assertTrue(result["example_reaches_goal"])
        self.assertEqual(result["steps"][1]["action"], "Exalted Orb")
        final = result["steps"][-1]["result_state"]["affixes"]
        self.assertEqual(sum(a["side"] == "Prefix" for a in final), 4)
        self.assertEqual(sum(a["side"] == "Suffix" for a in final), 2)
        self.assertTrue(next(a for a in final if a["id"] == "Strength1")["fractured"])
        for step in result["steps"]:
            for outcome in step["outcomes"]:
                self.assertTrue(set(SIX_GOALS + ["Strength1"]) <=
                                {a["id"] for a in outcome["state"]["affixes"]})

    def test_protection_and_explicit_material_limits_are_binding(self):
        protected = recovery_body()
        protected.pop("sacrificable")
        result = solve_scenario(protected)
        self.assertEqual(result["status"], "unreachable")
        self.assertIsNone(result["expected_cost"])
        self.assertFalse(result["bricked"])
        blocked = solve_scenario(dict(recovery_body(), allowed=["Orb of Augmentation", "Orb of Annulment"]))
        self.assertEqual(blocked["status"], "unreachable")
        with self.assertRaises(ValueError):
            solve_scenario(dict(recovery_body(), protected=["Dexterity1"]))

    def test_parser_and_origin_restrictions_survive_the_adapter(self):
        for text in (MAGIC.replace("82", "64.9x"), MAGIC + "\nunknown modifier",
                     "Rarity: Rare\nIron Ring\nItem Level: 82\n+20% to Maximum Quality (crafted)"):
            result = solve_scenario(dict(recovery_body(), text=text))
            self.assertEqual(result["status"], "unsupported")
            self.assertIsNone(result["expected_cost"])
            self.assertTrue(result["item"]["warnings"])
        with self.assertRaises(ValueError):
            solve_scenario(dict(recovery_body(), base="bow"))
        with self.assertRaises(ValueError):
            solve_scenario(dict(GEOMETRIC, junk_suffixes=1))

    def test_existing_legal_origins_are_retained_without_reveal_generation(self):
        text = "Rarity: Rare\nIron Ring\nItem Level: 82\n+5 to Dexterity (desecrated)\n+5 to Strength (crafted)"
        result = solve_scenario(dict(experimental=True, text=text, suffixes=["Dexterity1", "Strength1"], prices={}))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["expected_cost"], 0)
        self.assertEqual(result["steps"], [])
        flags = {a["id"]: a for a in result["start_state"]["affixes"]}
        self.assertTrue(flags["Dexterity1"]["desecrated"])
        self.assertTrue(flags["Strength1"]["crafted"])

    def test_special_capacities_and_unverified_magic_are_not_guessed(self):
        good = solve_scenario(dict(experimental=True, text=SIX, prefixes=SIX_GOALS, prices={}))
        self.assertEqual((good["status"], good["expected_cost"]), ("ok", 0))
        impossible = solve_scenario(dict(experimental=True, text=SIX.replace("Dusk Ring", "Iron Ring"),
                                        prefixes=SIX_GOALS, prices={}))
        self.assertEqual(impossible["status"], "unsupported")
        with self.assertRaises(ValueError):
            solve_scenario(dict(experimental=True, base_name="Iron Ring", item_level=82,
                                prefixes=SIX_GOALS, prices={}))
        bad = solve_scenario(dict(experimental=True, text="Rarity: Magic\nPenumbra Ring\nItem Level: 82",
                                 prefixes=["IncreasedLife1"], prices={"Orb of Transmutation": 1}))
        self.assertEqual(bad["status"], "unsupported")
        self.assertIn("unverified Magic", bad["msg"])

    def test_owned_limit_does_not_substitute_a_fresh_item(self):
        with patch("scenario.Solver.solve", side_effect=SearchLimit("fixture bound")) as solve:
            result = solve_scenario(recovery_body())
        self.assertEqual(solve.call_count, 1)
        self.assertEqual(result["status"], "limited")
        self.assertIsNone(result["expected_cost"])
        self.assertIn("Owned-item", result["msg"])

    def test_fresh_fallback_is_explicit_and_keeps_the_same_scenario(self):
        from solver import Solver
        original = Solver.solve
        calls = []
        def bounded(solver, *args, **kwargs):
            calls.append(solver.policy_mode)
            if solver.policy_mode == "recovery":
                raise SearchLimit("fixture bound")
            return original(solver, *args, **kwargs)
        with patch("scenario.Solver.solve", new=bounded):
            result = solve_scenario(GEOMETRIC)
        self.assertEqual(calls, ["recovery", "restart"])
        self.assertEqual(result["policy_scope"], "restart_fallback")
        self.assertAlmostEqual(result["expected_cost"], 289)
        self.assertTrue(any("fixture bound" in s for s in result["limitations"]))
        # The reported raw miss outcomes must still retain their actual groups.
        self.assertGreater(result["steps"][0]["outcomes_count"], 16)

    def test_allowed_essence_survives_cheaper_disallowed_equivalent(self):
        result = solve_scenario(dict(experimental=True,
                                     text="Rarity: Magic\nCrude Bow\nItem Level: 82\n+5 to Dexterity",
                                     prefixes=["LocalAddedPhysicalDamage1"],
                                     prices={"Essence of Abrasion": 1, "Greater Essence of Abrasion": 2},
                                     allowed=["Greater Essence of Abrasion"], methods=["essence"]))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["expected_cost"], 2)
        self.assertEqual(result["steps"][0]["action"], "Essence: Greater Essence of Abrasion")
        self.assertTrue(result["steps"][0]["result_state"]["affixes"])

    def test_imported_lines_remain_exact_and_floor_outputs_do_not_invent_tier_counts(self):
        result = solve_scenario(dict(recovery_body(), prefixes=["DamageWithBows1"]))
        initial = next(a for a in result["start_state"]["affixes"] if a["id"] == "DamageWithBows5")
        self.assertFalse(initial["representative"])
        self.assertEqual(initial["text"], "39% increased Damage with Bow Skills")
        floor = solve_scenario(dict(GEOMETRIC, suffixes=["IncreasedAttackSpeed1"],
                                    prices={"Perfect Orb of Transmutation": 1, "White Base": 2}))
        self.assertEqual(floor["status"], "ok")
        for step in floor["steps"]:
            for outcome in step["outcomes"]:
                for affix in outcome["state"]["affixes"]:
                    self.assertNotIn("represented_tier_count", affix)
        self.assertTrue(floor["steps"][0]["secures"][0]["or_better"])

    def test_snapshots_cannot_reintroduce_stale_or_wrong_league_prices(self):
        from prices import LEAGUE
        request = {k: v for k, v in GEOMETRIC.items() if k != "prices"}
        snapshot = dict(league=LEAGUE, provider_league=LEAGUE, stale=True, prices=GEOMETRIC["prices"])
        stale = solve_scenario(request, snapshot=snapshot)
        self.assertIsNone(stale["expected_cost"])
        self.assertIn("Orb of Transmutation", stale["missing_prices"])
        with self.assertRaises(ValueError):
            solve_scenario(request, snapshot=dict(snapshot, provider_league="Another league"))
        manual = solve_scenario(GEOMETRIC, snapshot=dict(snapshot, provider_league="Another league"))
        self.assertAlmostEqual(manual["expected_cost"], 289)

    def test_group_tier_compression_matches_uncompressed_weighted_recovery(self):
        from solver import Solver, State
        from test_solver_math import Mod
        pool = [Mod("a1", "a", 1, weight=2), Mod("a2", "a", 2), Mod("a3", "a", 3, weight=3),
                Mod("b1", "b", 1, "Suffix"), Mod("b2", "b", 2, "Suffix", 2),
                Mod("c1", "c", 1), Mod("c2", "c", 2),
                Mod("d1", "d", 1, "Suffix"), Mod("d2", "d", 2, "Suffix")]
        prices = {"Exalted Orb": 1, "Chaos Orb": 2, "Orb of Annulment": 1}
        for fractured, expected_action in ((frozenset(), "Orb of Annulment"),
                                            (frozenset({"b2"}), "Chaos Orb")):
            start = State("Rare", frozenset({"b2"}), 1, 0, frozenset({"a1"}), fractured=fractured)
            results = []
            for compressed in (False, True):
                model = Solver(pool, "quiver", 82, ["a2", "b2"], prices,
                               policy_mode="full", provenance="user_supplied")
                model.restricted = compressed
                values, policy = model.solve(start, time_budget=3)
                results.append((values[start], policy[start], model.search_stats["states"]))
            self.assertAlmostEqual(results[0][0], results[1][0], places=10)
            self.assertEqual(results[0][1], expected_action)
            self.assertEqual(results[1][1], expected_action)
            self.assertLess(results[1][2], results[0][2])
