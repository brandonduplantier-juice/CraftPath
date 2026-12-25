"""Cheapest and safest ordering, bench recipes and their prices."""
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from benches import FORGEMASTER, RECIPES, VARRIC
from catalog import table, well_goals
from guided import ALLOW_RISK, advise, plan_item
from route import OUT_OF_TIME

LIFE = {"Orb of Augmentation": .05, "Regal Orb": .4, "Greater Essence of the Body": .5}
MAGIC_VEST = "Rarity: Magic\nSlipstrike Vest\nItem Level: 82\n+30% to Fire Resistance"


def plan(priority=None, overrides=LIFE, **kwargs):
    body = dict(text=MAGIC_VEST, goals=[dict(id="IncreasedLife4", status="required")],
                unit="Exalted Orb", budget=5000, overrides=overrides) | kwargs
    return plan_item(body | ({"priority": priority} if priority else {}))


def modify(result):
    return [s for s in result["steps"] if s["strategy"] == "modify"]


class Priority(unittest.TestCase):
    def test_safest_takes_the_guaranteed_step(self):
        first = modify(plan("safest"))[0]
        self.assertEqual(first["currency"], "Greater Essence of the Body")
        self.assertTrue(first["forced"])

    def test_cheapest_takes_the_lowest_estimate(self):
        rows = modify(plan("cheapest"))
        self.assertEqual(rows[0]["currency"], "Orb of Augmentation")
        known = [s["estimate"] for s in rows if s["estimate"] is not None]
        self.assertEqual(known, sorted(known))
        self.assertTrue(all(s["estimate"] >= s["cost"] for s in rows if s["estimate"] is not None))

    def test_unpriced_steps_come_last(self):
        rows = modify(plan("cheapest"))
        missing = [s["estimate"] is None for s in rows]
        self.assertEqual(missing, sorted(missing))

    def test_safest_prefers_a_known_price_at_equal_risk(self):
        rows = [s for s in modify(plan("safest", {"Regal Orb": .4})) if not s["forced"] and not s["risks"] and s["pool"]]
        self.assertEqual(rows[0]["currency"], "Regal Orb")

    def test_safest_without_prices_starts_simple(self):
        rows = [s for s in modify(plan("safest", {})) if not s["forced"]]
        self.assertEqual(len(rows[0]["materials"]), 1)

    def test_unknown_priority_is_rejected(self):
        with self.assertRaises(ValueError):
            plan("fastest")

    def test_estimate_is_not_offered_as_a_chance(self):
        for priority in ("safest", "cheapest"):
            for step in modify(plan(priority)):
                self.assertTrue(step["forced"] or step["probability"] is None)

    def test_cheap_finished_item_beats_a_dear_craft(self):
        self.assertIn("Buy the finished item", plan("cheapest", finished_price=.1)["summary"])

    def test_popular_items(self):
        """Every starter template plans both ways from one finished goal."""
        prices = {"Exalted Orb": 1, "Greater Exalted Orb": 3, "Perfect Exalted Orb": 60,
                  "Orb of Annulment": 40, "Omen of Dextral Exaltation": 9, "Omen of Sinistral Exaltation": 14}
        for row in app.test_client().get("/api/library").json["templates"]:
            goal = row["goal_details"][0]
            line = re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", r"\1", "\n".join(goal["text"]))
            text = (f"Rarity: Rare\nTest\n{row['base_name']}\nItem Level: 82\n--------\n"
                    f"{{ {goal['side']} Modifier (Tier: {goal['tier']}) }}\n{line}")
            for priority in ("safest", "cheapest"):
                with self.subTest(item=row["token"], priority=priority):
                    rows = modify(plan(priority, prices, text=text, goals=row["goals"], protected=[goal["id"]]))
                    self.assertTrue(rows)
                    self.assertFalse(rows[0]["risks"])
                    self.assertIsNotNone(rows[0]["cost"])


class Route(unittest.TestCase):
    prices = {"Divine Orb": 300, "Orb of Transmutation": .05, "Orb of Augmentation": .05, "Regal Orb": .4,
              "Exalted Orb": 1, "Greater Exalted Orb": 3, "Orb of Annulment": 40, "Chaos Orb": 12,
              "Greater Essence of the Body": .5}

    def route(self, **kwargs):
        goals = [dict(id="IncreasedLife4", status="required"), dict(id="ColdResist1", status="required")]
        return plan("route", self.prices, **(dict(goals=goals) | kwargs))

    def test_covers_every_required_goal(self):
        result = self.route()
        route = result["route"]
        self.assertEqual((route["status"], route["start"]), ("ok", "modify"))
        added = " ".join(text for s in route["steps"] for text in s["adds"])
        self.assertIn("Life", added)
        self.assertIn("Cold Resistance", added)
        self.assertGreaterEqual(route["total"], route["steps"][0]["cost"])
        self.assertFalse(route["risks_protected"])

    def test_the_risk_advice_names_a_control_that_is_on_the_page(self):
        page = (Path(__file__).parent / "static" / "workspace.js").read_text(encoding="utf-8")
        button, section, box = re.findall(r'"(.+?)"', ALLOW_RISK)
        self.assertIn(f"btn('previous','{button}')", page)
        self.assertIn(f">{box}</label>", page)
        self.assertIn(f"<summary>{section}</summary>", page)

    def test_a_route_that_could_lose_a_kept_line_is_explained_not_offered(self):
        case = StartingOver()
        route = case.plan("route", "Rare", case.bad, base_price=1000, budget=10**6)["route"]
        self.assertTrue(route["risks_protected"])
        self.assertEqual(route["steps"][0]["materials"], ["Orb of Annulment"])
        self.assertIn("Allow steps that could remove stats you want to keep", route["note"])

    def test_total_is_the_same_in_another_unit(self):
        exalted, divine = self.route()["route"]["total"], self.route(unit="Divine Orb")["route"]["total"]
        self.assertAlmostEqual(exalted / 300, divine, places=5)

    def test_guaranteed_route_keeps_protection(self):
        route = plan("route", {"Greater Essence of the Body": .5})["route"]
        self.assertFalse(route["risks_protected"])
        self.assertTrue(route["steps"][0]["certain"])
        self.assertEqual(modify(plan("route", {"Greater Essence of the Body": .5}))[0]["materials"],
                         route["steps"][0]["materials"])
        self.assertEqual(route["total"], .5)

    def test_buying_wins_when_cheaper(self):
        result = self.route(finished_price=.2)
        self.assertEqual(result["route"]["best"], "buy")
        self.assertIn("Buy the finished item", result["summary"])

    def test_new_base_is_compared_when_priced(self):
        result = plan("route", self.prices, base_price=.1)
        self.assertEqual({c["id"] for c in result["route"]["compared"]}, {"modify", "scratch"})
        totals = [c["total"] for c in result["route"]["compared"]]
        self.assertEqual(totals, sorted(totals))

    def test_abandoning_the_item_is_shown_as_starting_over(self):
        result = self.route(base_price=.01)
        route = result["route"]
        self.assertEqual((route["start"], route["best"]), ("scratch", "scratch"))
        self.assertTrue(route["steps"][0]["materials"])
        self.assertTrue(result["summary"].startswith("Start with a normal base"))

    def test_starts_from_a_base_without_an_item(self):
        result = self.route(text="", base_name="Slipstrike Vest", item_level=82)
        self.assertEqual(result["route"]["start"], "scratch")
        self.assertTrue(result["route"]["base_included"])

    def test_missing_rates_do_not_invent_a_total(self):
        route = plan("route", {}, unit="Divine Orb")["route"]
        self.assertIsNone(route["total"])
        self.assertTrue(route["note"])

    def test_other_priorities_skip_the_search(self):
        self.assertIsNone(plan("cheapest")["route"])

    def test_boots_with_three_resistances_find_a_route(self):
        # Used to stop at the state limit and report no way to continue the item.
        boots = next(b["name"] for b in app.test_client().get("/api/workspace").json["bases"]
                     if b["token"] == "boots_str")
        essences = {f"{tier}Essence of {kind}": price for kind in ("Thawing", "Grounding")
                    for tier, price in (("Lesser ", 1), ("", 3), ("Greater ", 5))}
        route = plan("route", self.prices | essences,
                     text=f"Rarity: Magic\n{boots}\nItem Level: 82\n"
                          "30% increased Movement Speed\n+38% to Fire Resistance",
                     goals=[dict(id=g, status="required") for g in
                            ("MovementVelocity5", "FireResist6", "ColdResist1", "LightningResist1")])["route"]
        self.assertEqual((route["status"], route["start"]), ("ok", "modify"), route["note"])
        self.assertIn("counts one at 1 Exalted Orb", route["note"])
        self.assertTrue(any(c["id"] == "scratch" for c in route["compared"]))
        self.assertAlmostEqual(route["direct"], sum(s["cost"] for s in route["steps"]))
        self.assertLessEqual(route["direct"], route["total"])


class PerfectEssences(unittest.TestCase):
    battle, dextral = "Perfect Essence of Battle", "Omen of Dextral Crystallisation"
    goals = [dict(id="LocalIncreasedPhysicalDamagePercent6", status="required"),
             dict(id="EssenceAttackSkillLevel1H1", status="required")]
    bow = "Rarity: Rare\nTest\nWarmonger Bow\nItem Level: 82\n--------\n140% increased Physical Damage\n"

    def plan(self, lines, **kwargs):
        return plan(kwargs.pop("priority", "safest"), {self.battle: 33, self.dextral: 81, "Exalted Orb": 1},
                    **(dict(text=self.bow + lines, goals=self.goals) | kwargs))

    def test_omen_keeps_the_protected_side_safe(self):
        result = self.plan("+22 to Dexterity", sacrificable=["Dexterity5"],
                           protected=["LocalIncreasedPhysicalDamagePercent6"])
        step = modify(result)[0]
        self.assertEqual((step["materials"], step["cost"], step["risks"]),
                         ([self.dextral, self.battle], 114, ["+22 to Dexterity"]))
        self.assertTrue(step["forced"])
        route = self.plan("+22 to Dexterity", sacrificable=["Dexterity5"], priority="route",
                          protected=["LocalIncreasedPhysicalDamagePercent6"])["route"]
        self.assertEqual((route["total"], route["steps"][0]["materials"]), (114, [self.dextral, self.battle]))

    def test_a_full_side_loses_one_of_its_own_lines_without_an_omen(self):
        suffixes = ["12% increased Attack Speed", "+22 to Dexterity", "31% increased Critical Hit Chance"]
        steps = [s for s in modify(self.plan("\n".join(suffixes), risk=True)) if self.battle in s["materials"]]
        self.assertEqual([(s["materials"], s["risks"]) for s in steps], [([self.battle], suffixes)])

    def test_running_out_of_time_does_not_give_up_a_nearly_finished_item(self):
        limited = dict(OUT_OF_TIME)
        def slow(start, *args, **kwargs):
            return limited if "text" in start else dict(status="ok", total=500., direct=400., note="", steps=[dict(
                action="Orb of Transmutation", materials=["Orb of Transmutation"], cost=.1, adds=[], locks=False,
                certain=True, bench=[], if_missed=[])])
        junk = "+22 to Dexterity\n15% reduced Attribute Requirements\n12% increased Attack Speed"
        with patch("route.solve", slow), patch("guided.solve", slow):
            for priority in ("safest", "cheapest", "route"):
                with self.subTest(priority):
                    # Only unwanted suffixes can go, so the Essence is certain to finish the bow.
                    sure = plan(priority, {self.battle: 33}, text=self.bow + junk, base_price=1, budget=10**6, goals=self.goals,
                                protected=["LocalIncreasedPhysicalDamagePercent6"],
                                sacrificable=["Dexterity5", "ReducedLocalAttributeRequirements1", "LocalIncreasedAttackSpeed3"])
                    self.assertIsNone(sure["restart"])
                    self.assertEqual(modify(sure)[0]["materials"], [self.battle])
                    if priority == "route":
                        self.assertEqual((sure["route"]["start"], sure["route"]["total"]), ("modify", 33))
                    # Here it could take a wanted suffix. Say so instead of starting over.
                    risky = plan(priority, {self.battle: 33}, text=self.bow + junk, base_price=1, budget=10**6,
                                 goals=self.goals + [dict(id="LocalIncreasedAttackSpeed3", status="required")],
                                 protected=["LocalIncreasedPhysicalDamagePercent6", "LocalIncreasedAttackSpeed3"],
                                 sacrificable=["Dexterity5", "ReducedLocalAttributeRequirements1"])
                    self.assertIsNone(risky["restart"])
                    self.assertIn(self.battle, risky["summary"])
                    self.assertIn(ALLOW_RISK, risky["summary"])
                    # With unwanted lines on Keep too, free those before risking everything.
                    held = plan(priority, {self.battle: 33}, text=self.bow + junk, base_price=1, budget=10**6, goals=self.goals)
                    self.assertIsNone(held["restart"])
                    self.assertIn("+22 to Dexterity", held["summary"])
                    self.assertIn("Can lose", held["summary"])
                    self.assertNotIn(ALLOW_RISK, held["summary"])

    def finish_with(self, priority, lines, keep, goals=()):
        prices = {self.battle: 33, "Omen of Sinistral Crystallisation": 80, "Omen of Sinistral Exaltation": 5,
                  "Exalted Orb": 1, "Orb of Transmutation": .1, "Orb of Augmentation": .1, "Regal Orb": 1}
        return plan(priority, prices, text=self.bow + lines, base_price=1, budget=10**6, protected=keep,
                    goals=self.goals + [dict(id=g, status="required") for g in goals])

    def test_every_mode_shows_the_filler_the_last_stat_needs(self):
        # Both kept suffixes and the kept prefix are wanted, so the Essence needs a line it may remove.
        wanted = ["Dexterity5", "LocalIncreasedAttackSpeed3"]
        for priority in ("safest", "cheapest", "route"):
            with self.subTest(priority):
                result = self.finish_with(priority, "+22 to Dexterity\n12% increased Attack Speed",
                                          ["LocalIncreasedPhysicalDamagePercent6", *wanted], wanted)
                step = modify(result)[0]
                self.assertEqual(step["materials"], ["Omen of Sinistral Exaltation", "Exalted Orb"])
                self.assertTrue(step["sets_up"])
                self.assertIsNone(result["restart"])
                self.assertIn("Omen of Sinistral Exaltation", result["summary"])

    def test_the_essence_waits_for_stats_that_can_miss(self):
        for priority in ("safest", "cheapest"):
            with self.subTest(priority):
                result = plan(priority, {self.battle: 33, "Exalted Orb": 1, "Orb of Transmutation": .1, "Orb of Augmentation": .1,
                                         "Regal Orb": 1}, text=self.bow.replace("140% increased Physical Damage\n", "+22 to Dexterity\n+9 to Strength\n"),
                              base_price=1, budget=10**6, goals=self.goals, protected=[], sacrificable=["Dexterity5", "Strength2"])
                self.assertFalse(modify(result) and self.battle in modify(result)[0]["materials"] and not result["restart"])

    def test_finished_stat_is_recognised_and_limited_to_one(self):
        done = self.plan("+2 to Level of all Attack Skills (crafted)")
        self.assertEqual(modify(done), [])
        with self.assertRaisesRegex(ValueError, "one Perfect Essence stat"):
            self.plan("", goals=[self.goals[1], dict(id="EssenceDamageasExtraFire1", status="required")])


class WellOfSouls(unittest.TestCase):
    ring = "Rarity: Rare\nTest\nIron Ring\nItem Level: 82\n--------\n"
    prices = {"Preserved Collarbone": 75, "Omen of the Blackblooded": 8, "Exalted Orb": 1, "Orb of Annulment": 100}

    def setUp(self):
        self.goal = next(mid for mid, m in well_goals("ring").items() if "Mana Leeched" in m["text"][0])

    def plan(self, lines, mode="cheapest", goals=(), **kw):
        return plan(mode, self.prices, text=self.ring + lines,
                    goals=[dict(id=g, status="required") for g in (self.goal, *goals)], **kw)

    def test_a_base_that_cannot_be_planned_still_gets_an_answer(self):
        result = plan("cheapest", self.prices, text="", base_name="Absent Amulet", item_level=82,
                      goals=[dict(id="IncreasedLife4", status="required")])
        self.assertEqual(result["steps"], [])
        self.assertTrue(result["warnings"])

    def test_names_the_matching_omen_and_the_place(self):
        step = modify(self.plan("+5 to Strength\n+5 to Dexterity"))[0]
        self.assertEqual(step["materials"], ["Omen of the Blackblooded", "Preserved Collarbone"])
        self.assertEqual([b["station"] for b in step["bench"]], ["Well of Souls"])
        self.assertEqual((step["cost"], step["estimate"], step["probability"], step["risks"]), (83, None, None, []))
        self.assertIn("No odds are published", step["certainty"])

    def test_fills_other_slots_first_but_keeps_the_last_one(self):
        both = ["ColdResist6"]
        spare = ["Strength1", "Dexterity1"]
        first = modify(self.plan("+5 to Strength", goals=both, sacrificable=spare[:1]))[0]
        self.assertEqual(first["materials"][-1], "Exalted Orb")
        last = modify(self.plan("+5 to Strength\n+5 to Dexterity", goals=both, sacrificable=spare))[0]
        self.assertEqual(last["materials"][-1], "Preserved Collarbone")

    def test_full_route_says_why_there_is_no_total(self):
        route = self.plan("+5 to Strength", "route")["route"]
        self.assertIsNone(route["total"])
        self.assertIn("odds are not published", route["note"])

    def test_full_side_needs_an_expendable_line(self):
        full = ("+5 to Strength\n+5 to Dexterity\n+5 to Intelligence\n+10 to maximum Life\n+10 to maximum Mana\n"
                "+15 to Accuracy Rating")
        self.assertFalse([s for s in modify(self.plan(full)) if s["materials"][-1] == "Preserved Collarbone"])
        ids = ["Strength1", "Dexterity1", "Intelligence1", "IncreasedLife1", "IncreasedMana1", "IncreasedAccuracy1"]
        prices = self.prices | {"Omen of Dextral Necromancy": 60}
        steps = modify(plan("cheapest", prices, text=self.ring + full, sacrificable=ids, goals=[dict(id=self.goal, status="required")]))
        risks = {s["currency"]: len(s["risks"]) for s in steps}
        self.assertEqual(risks["Preserved Collarbone"], 6)
        self.assertEqual(risks["Omen of Dextral Necromancy + Preserved Collarbone"], 3)

    def test_second_reveal_is_blocked(self):
        result = self.plan("+5 to Strength\n+5 to Dexterity (desecrated)")
        self.assertFalse([s for s in modify(result) if s["materials"][-1] == "Preserved Collarbone"])
        self.assertTrue(any("already has a revealed stat" in b for b in result["blocked"]))

    def test_a_revealed_stat_gets_a_full_route_only_when_it_is_safe(self):
        text = "15% increased amount of Mana Leeched (desecrated)\n+38% to Fire Resistance"
        self.assertIn("could cost you the Well of Souls stat", self.plan(text, "route", ["ColdResist6"])["route"]["note"])
        prices = self.prices | {"Omen of Sinistral Exaltation": 5, "Omen of Sinistral Annulment": 5}
        route = plan("route", prices, text=self.ring + text, goals=[dict(id=g, status="required") for g in (self.goal, "IncreasedLife4")])["route"]
        self.assertEqual(route["status"], "ok", route["note"])


    def test_a_missed_reveal_says_when_a_new_item_is_cheaper(self):
        prices = self.prices | {"Orb of Transmutation": .1, "Orb of Augmentation": .1, "Regal Orb": 1}
        lines = "+38% to Fire Resistance\n+5 to Strength\n+5 to Dexterity (desecrated)"
        for priority in ("safest", "cheapest", "route"):
            with self.subTest(priority):
                result = plan(priority, prices, text=self.ring + lines, base_price=1, protected=["FireResist7"],
                              sacrificable=["Strength1", "Dexterity1"], goals=[dict(id=g, status="required") for g in (self.goal, "FireResist7")])
                self.assertIn("another reveal", result["restart"]["note"])
                self.assertIn("before the Well of Souls", result["summary"])
        cheap = plan("cheapest", prices | {"Orb of Annulment": .01}, text=self.ring + "+5 to Strength\n+5 to Dexterity (desecrated)",
                     base_price=100, protected=[], sacrificable=["Strength1", "Dexterity1"], goals=[dict(id=self.goal, status="required")])
        self.assertIsNone(cheap["restart"])
        self.assertEqual(modify(cheap)[0]["materials"], ["Orb of Annulment"])

    def test_reaches_a_rare_when_only_the_revealed_stat_is_wanted(self):
        prices = self.prices | {"Orb of Transmutation": .1, "Orb of Alchemy": 5, "Regal Orb": 1}
        fresh = plan("cheapest", prices, text="", base_name="Iron Ring", item_level=82, goals=[dict(id=self.goal, status="required")])
        self.assertEqual(fresh["steps"][0]["materials"], ["Orb of Transmutation"])
        magic = plan("cheapest", prices, text="Rarity: Magic\nIron Ring\nItem Level: 82\n+5 to Strength", goals=[dict(id=self.goal, status="required")])
        self.assertEqual(modify(magic)[0]["materials"], ["Regal Orb"])


class LockAdvice(unittest.TestCase):
    def test_a_priced_lock_does_not_ask_for_prices(self):
        step = dict(currency="Fracturing Orb", materials=["Fracturing Orb"], cost=800, estimate=None, sets_up=False, forced=False)
        self.assertTrue(advise("cheapest", [step], None, "Exalted Orb").startswith("Use Fracturing Orb"))
        self.assertIn("missing prices", advise("cheapest", [dict(step, cost=None)], None, "Exalted Orb"))


class Whittling(unittest.TestCase):
    omen = "Omen of Whittling"
    ring = "Rarity: Rare\nTest\nIron Ring\nItem Level: 82\n--------\n"

    def risks(self, lines):
        result = plan("safest", {"Chaos Orb": 1, self.omen: 5}, text=self.ring + lines, risk=True,
                      goals=[dict(id="ColdResist6", status="required")])
        return [s["risks"] for s in modify(result) if s["materials"] == [self.omen, "Chaos Orb"]]

    def test_only_the_lowest_level_line_is_at_risk(self):
        # The Life line is the higher tier number but Strength has the lower level.
        self.assertEqual(self.risks("+38% to Fire Resistance\n+5 to Strength\n+85 to maximum Life"), [["+5 to Strength"]])

    def test_tied_lines_are_all_at_risk(self):
        self.assertEqual(self.risks("+38% to Fire Resistance\n+5 to Strength\n+5 to Dexterity"),
                         [["+5 to Strength", "+5 to Dexterity"]])

    def test_withheld_when_a_locked_line_is_lowest(self):
        self.assertEqual(self.risks("+38% to Fire Resistance\n+5 to Strength (fractured)"), [])


class FracturingRoute(unittest.TestCase):
    def route(self, lock):
        # Two top goals are owned and the base is dear, so losing one is costly.
        text = ("Rarity: Rare\nTest\nIron Ring\nItem Level: 82\n--------\n+38% to Fire Resistance\n"
                "+38% to Cold Resistance\n+5 to Strength\n+10 to maximum Life")
        prices = {"Orb of Transmutation": 1, "Orb of Augmentation": 1, "Regal Orb": 1, "Exalted Orb": 1,
                  "Chaos Orb": 5, "Orb of Annulment": 50}
        if lock:
            prices["Fracturing Orb"] = lock
        mods = ["FireResist7", "ColdResist7", "Strength1", "IncreasedLife1"]
        return plan("route", prices, text=text, base_price=500, budget=10**6, protected=[], sacrificable=mods,
                    goals=[dict(id=g, status="required") for g in ("FireResist7", "ColdResist7", "LightningResist7")])

    def test_locks_a_line_only_when_it_lowers_the_total(self):
        without, cheap, dear = self.route(None), self.route(1), self.route(2 * 10**5)
        self.assertLess(cheap["route"]["total"], without["route"]["total"])
        self.assertIn("Fracturing Orb", [s["action"] for s in cheap["route"]["steps"]])
        self.assertEqual(dear["route"]["total"], without["route"]["total"])
        self.assertFalse(any(s["locks"] for s in dear["route"]["steps"]))

    def test_first_step_says_what_a_wrong_lock_means(self):
        result = self.route(1)
        self.assertTrue(result["route"]["steps"][0]["locks"])
        step = modify(result)[0]
        self.assertEqual((step["currency"], step["risks"], step["estimate"]), ("Fracturing Orb", [], None))
        self.assertIn("Locks one of 4 lines at random, and 2 of them", step["certainty"])


class StartingOver(unittest.TestCase):
    """A hit must not be thrown away, and a hopeless item must not be kept."""
    ring = "Rarity: %s\nTest\nIron Ring\nItem Level: 82\n--------\n"
    prices = {"Orb of Transmutation": .3, "Orb of Augmentation": .15, "Regal Orb": .9, "Exalted Orb": 1,
              "Chaos Orb": 13, "Orb of Annulment": 118, "Undying Hide": 1400, "Eternal Gold": 1400, "Auric Gold": 90}
    goals = [dict(id=g, status="required") for g in ("FireResist1", "ColdResist1", "IncreasedMana1")]
    bad = "+38% to Fire Resistance\n+5 to Strength\n+5 to Dexterity"

    def plan(self, priority, rarity, lines, **kwargs):
        name = self.ring if rarity == "Rare" else self.ring.replace("Test\n", "")
        return plan(priority, self.prices, text=name % rarity + lines, goals=self.goals, **kwargs)

    def test_full_route_keeps_an_item_after_a_hit(self):
        kept = self.plan("route", "Magic", "+38% to Fire Resistance", base_price=1)["route"]
        free = self.plan("route", "Magic", "+38% to Fire Resistance", base_price=1,
                         protected=[], sacrificable=["FireResist7"])["route"]
        self.assertEqual((kept["start"], kept["best"]), ("modify", "modify"))
        self.assertLessEqual(kept["total"], free["total"] * 1.5)

    def test_step_modes_suggest_a_new_base_when_the_item_is_not_worth_it(self):
        bad = dict(protected=["FireResist7"], sacrificable=["Strength1", "Dexterity1"])
        for priority in ("safest", "cheapest"):
            with self.subTest(priority):
                result = self.plan(priority, "Rare", self.bad, base_price=1, **bad)
                self.assertTrue(result["restart"]["base_known"])
                self.assertTrue(result["summary"].startswith("Start again on a normal base"))

    def test_counts_an_unpriced_base_at_one_exalted_and_says_so(self):
        vest = ("Rarity: Rare\nTest\nSlipstrike Vest\nItem Level: 82\n--------\n+5 to Dexterity\n"
                "+30 to Evasion Rating\n+10 to maximum Life\n20% increased Evasion Rating")
        result = plan("safest", {"Undying Hide": 1400, "Orb of Transmutation": .3, "Exalted Orb": 1}, text=vest,
                      allowed=["Undying Hide", "Orb of Transmutation"],
                      goals=[dict(id="IncreasedLife2", status="required")],
                      sacrificable=["LocalIncreasedEvasionRating2", "IncreasedLife1", "LocalIncreasedEvasionRatingPercent1"])
        self.assertFalse(result["restart"]["base_known"])
        self.assertTrue(result["summary"].startswith("Start again on a normal base"))
        self.assertIn("counts one at 1 Exalted Orb", result["restart"]["note"])

    def test_other_currency_units_work(self):
        result = plan("safest", LIFE | {"Divine Orb": 240},
                      unit="Divine Orb", budget=100)
        self.assertTrue(modify(result))

    def test_a_good_item_is_not_questioned(self):
        result = self.plan("safest", "Magic", "+38% to Fire Resistance", base_price=500)
        self.assertIsNone(result["restart"])

    def test_safest_does_not_open_with_a_reforge_when_another_step_exists(self):
        result = self.plan("safest", "Rare", "+38% to Fire Resistance\n+5 to Strength", sacrificable=["Strength1"],
                           protected=["FireResist7"])
        steps = [s["materials"][0] for s in modify(result)]
        marks = [n for n in steps if n.endswith("Gold")]
        self.assertTrue(marks)
        self.assertEqual(steps[-len(marks):], marks)

    def test_everything_on_keep_names_the_lines_to_release(self):
        result = self.plan("safest", "Rare", self.bad)
        self.assertEqual(modify(result), [])
        self.assertIn("+5 to Strength; +5 to Dexterity. Set the ones you do not need to Can lose", result["summary"])
        self.assertNotIn("Fire", result["summary"])


class Benches(unittest.TestCase):
    name, source, lowest = "Greater Essence of the Body", "Essence of the Body", "Lesser Essence of the Body"

    def step(self, **prices):
        overrides = {n: v for n, v in zip((self.name, self.source, self.lowest),
                     (prices.get("greater"), prices.get("normal"), prices.get("lesser"))) if v is not None}
        result = plan("safest", overrides)
        return result, next(s for s in modify(result) if s["currency"] == self.name)

    def test_recipe_names_exist(self):
        names = {e["name"] for rows in table("essences_by_class").values() for e in rows}
        for made, used in RECIPES.items():
            self.assertIn(made, names)
            self.assertIn(used, names)

    def test_cheaper_recipe_is_used(self):
        result, step = self.step(greater=10, normal=2)
        self.assertEqual(step["cost"], 6)
        self.assertEqual(step["bench"][0]["station"], FORGEMASTER)
        self.assertEqual(step["bench"][0]["inputs"], [3, self.source])
        self.assertEqual(step["bench"][0]["direct"], 10)
        self.assertEqual(result["quotes"][self.name]["value"], 6)

    def test_two_combines(self):
        _, step = self.step(greater=10, normal=5, lesser=.5)
        self.assertEqual(step["cost"], 4.5)
        self.assertEqual(step["bench"][0]["inputs"], [9, self.lowest])

    def test_direct_purchase_wins_ties(self):
        _, step = self.step(greater=6, normal=2)
        self.assertEqual((step["cost"], step["bench"]), (6, []))

    def test_missing_prices_stay_unknown(self):
        _, step = self.step()
        self.assertIsNone(step["cost"])
        self.assertEqual(step["bench"], [])

    def test_forgemark_names_its_bench(self):
        text = ("Rarity: Rare\nTest\nIron Ring\nItem Level: 60\n--------\n"
                "+25% to Fire Resistance")
        result = plan("safest", {"Vermilion Gold": 1}, text=text, risk=True,
                      goals=[dict(id="ColdResist4", status="required")])
        marks = [s for s in modify(result) if "Vermilion Gold" in s["currency"]]
        for step in marks:
            self.assertEqual(step["bench"][-1]["station"], VARRIC)
        self.assertTrue(marks, result["warnings"])

    def test_every_bad_line_is_marked_before_the_only_reforge(self):
        # Life is a prefix, so marking it cannot give a resistance. Fire is met.
        text = ("Rarity: Rare\nTest\nIron Ring\nItem Level: 60\n--------\n"
                "+25% to Fire Resistance\n+10 to Strength\n+10 to Dexterity\n+20 to maximum Life")
        result = plan("cheapest", {"Vermilion Gold": 2}, text=text, risk=True, allowed=["Vermilion Gold"],
                      protected=["FireResist4"],
                      goals=[dict(id="FireResist4", status="required"), dict(id="ColdResist1", status="required")])
        step, = modify(result)
        self.assertEqual(step["currency"], "2 × Vermilion Gold")
        self.assertEqual((step["materials"], step["cost"]), (["Vermilion Gold"] * 2, 4))
        self.assertEqual(step["risks"], ["+10 to Strength", "+10 to Dexterity"])
        self.assertIsNone(step["estimate"])
        self.assertIn("One try only", step["certainty"])
        self.assertEqual([b["station"] for b in step["bench"]], [VARRIC])

    def test_a_mark_that_cannot_reach_a_goal_is_not_suggested(self):
        text = "Rarity: Rare\nTest\nIron Ring\nItem Level: 60\n--------\n+10 to Dexterity"
        result = plan("cheapest", {"Vermilion Gold": 1}, text=text, risk=True, allowed=["Vermilion Gold"],
                      goals=[dict(id="IncreasedLife1", status="required")])
        self.assertEqual(modify(result), [])


if __name__ == "__main__":
    unittest.main()
