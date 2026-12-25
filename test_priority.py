"""Cheapest and safest ordering, bench recipes and their prices."""
import re
import unittest

from app import app
from benches import FORGEMASTER, RECIPES, VARRIC
from catalog import table
from guided import plan_item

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
        self.assertTrue(route["risks_protected"])
        added = " ".join(text for s in route["steps"] for text in s["adds"])
        self.assertIn("Life", added)
        self.assertIn("Cold Resistance", added)
        self.assertGreaterEqual(route["total"], route["steps"][0]["cost"])
        # Annulment threatens the protected line, so it is explained, not offered.
        self.assertEqual(route["steps"][0]["materials"], ["Orb of Annulment"])
        self.assertIn("Allow protected losses", route["note"])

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
        self.assertFalse(result["route"]["base_included"])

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
        self.assertIn("Enter a normal base price", route["note"])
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

    def test_finished_stat_is_recognised_and_limited_to_one(self):
        done = self.plan("+2 to Level of all Attack Skills (crafted)")
        self.assertEqual(modify(done), [])
        with self.assertRaisesRegex(ValueError, "one Perfect Essence stat"):
            self.plan("", goals=[self.goals[1], dict(id="EssenceDamageasExtraFire1", status="required")])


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
