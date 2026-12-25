"""Acceptance, risk, pricing and API boundary tests. No network calls."""
from dataclasses import replace
import os
import unittest
from unittest.mock import patch

from app import app
from catalog import pool
from crafting_rules import additions, candidates, marks, IRON, HIDE, GOLD, FLOORS, UNCONFIRMED_CAP
from examples import QUIVER, PARTIAL, BOW, PRESETS
from guided import plan_item
from item_parser import import_item
from item_state import RolledAffix


def quiver(**kwargs):
    return plan_item(dict(text=QUIVER, goals=PRESETS["quiver"], budget=100,
                          alternative="Primed Quiver") | kwargs)


def steps(plan, key="modify"):
    return [s for s in plan["steps"] if s["strategy"] == key]


def item(text):
    return import_item(dict(text=text))[1]


class Guided(unittest.TestCase):
    def test_full_and_protected(self):
        p = quiver(finished_price=20)
        self.assertEqual(set(s["id"] for s in p["strategies"]), {"keep","buy","partial","scratch","modify","forge"})
        self.assertFalse(steps(p))
        self.assertIn("+1 to Level of all Projectile Skills", " ".join(p["warnings"]))
        self.assertIn("No seventh", " ".join(p["warnings"]))
        self.assertFalse(any("Exalted" in s["currency"] for s in steps(quiver(risk=True))))
        self.assertTrue(any("Projectile Skills" in line for s in steps(quiver(risk=True))
                            if "Chaos" in s["currency"] for line in s["risks"]))

    def test_targeted_forgemark(self):
        p = quiver(sacrificable=["ManaGainedFromEnemyDeath6"])
        self.assertEqual({s["currency"] for s in steps(p)}, {"Sanguine Iron", "Sovereign Iron"})
        self.assertIn("Crimson Iron supports item level 64 or below; this item is level 82.", p["blocked"])
        # Risk consent and a cheap override cannot make an illegal craft legal.
        forbidden = quiver(allowed=["Crimson Iron"], risk=True,
                          sacrificable=["ManaGainedFromEnemyDeath6"],
                          overrides={"Crimson Iron":1, "Divine Orb":150})
        self.assertFalse(steps(forbidden))
        for s in candidates(item(QUIVER + " (fractured)")):
            self.assertNotIn(s.currency, IRON)

    def test_basic_forgemark_level_boundaries(self):
        for base, mark in (("Primed Quiver", "Crimson Iron"),
                           ("Rawhide Belt", "Scarlet Hide"), ("Iron Ring", "Vermilion Gold")):
            for level in (64, 65, 82):
                with self.subTest(base=base, level=level):
                    state = import_item(dict(base_name=base, item_level=level))[1]
                    row = next(r for r in pool(state.base_token).values() if r["level"] == 1)
                    affix = RolledAffix.from_row(row, line="Existing modifier")
                    state = replace(state, rarity="Rare").with_added(affix)
                    options = [o for o in candidates(state) if o.currency == mark]
                    self.assertEqual(bool(options), level <= 64)
                    if options:
                        self.assertEqual(options[0].at_risk, (affix,))
                        self.assertTrue(options[0].irreversible)

    def test_higher_forgemarks_use_their_floor_and_carry_a_warning(self):
        for base in ("Primed Quiver", "Rawhide Belt", "Iron Ring"):
            for level in (34, 35, 49, 50, 65, 82):
                with self.subTest(base=base, level=level):
                    state = import_item(dict(base_name=base, item_level=level))[1]
                    row = next(r for r in pool(state.base_token).values() if r["level"] == 1)
                    state = replace(state, rarity="Rare").with_added(RolledAffix.from_row(row))
                    offered = {o.currency: o for o in candidates(state)}
                    for metals in (IRON, HIDE, GOLD):
                        for mark, floor in zip(metals[1:], (35, 50)):
                            if mark not in marks(state.item_class):
                                continue
                            self.assertEqual(mark in offered, level >= floor)
                            if mark in offered:
                                self.assertIn(UNCONFIRMED_CAP, offered[mark].reason)
                                self.assertTrue(offered[mark].irreversible)

    def test_prices_spend_caps_and_outcome(self):
        cfg = dict(text=PARTIAL, allowed=["Exalted Orb"], overrides={"Divine Orb":150})
        self.assertAlmostEqual(steps(quiver(**cfg))[0]["cost"], 1/150)
        self.assertFalse(steps(quiver(**cfg, max_attempt=.001)))
        self.assertFalse(quiver(**cfg, spent=101)["steps"])
        self.assertFalse(steps(quiver(**cfg, spent=99.999)))
        changed = QUIVER.replace("Gain 25 Mana per Enemy Killed", "14% increased Attack Speed (fractured)")
        p = quiver(text=changed, spent=2.25)
        self.assertEqual(p["remaining"], 97.75)
        self.assertIn("goals met", p["summary"])
        self.assertFalse(steps(p))

    def test_partial_affordability(self):
        p = quiver(partial_text=PARTIAL, partial_price=99, unit="Exalted Orb")
        self.assertEqual(steps(p, "partial")[0]["cost"], 1)
        self.assertEqual(p["strategies"][1]["entry_with_step"], 100)
        self.assertFalse(steps(quiver(partial_text=PARTIAL, partial_price=101), "partial"))
        self.assertFalse(steps(quiver(partial_text=PARTIAL.replace("38%", "24%")), "partial"))
        low = PARTIAL.replace("82", "65").replace("38% increased Projectile Speed", "")
        self.assertFalse(steps(quiver(partial_text=low), "partial"))

    def test_unknowns_and_corruption(self):
        for text in [QUIVER + "\nCorrupted", QUIVER + "\nUnknown effect", QUIVER + " (forgemarked)"]:
            self.assertFalse(steps(quiver(text=text, risk=True)))
        self.assertFalse(steps(quiver(allowed=[])))
        self.assertTrue(all(s["probability"] is None for s in quiver()["steps"]))

    def test_floor_exception_and_denominator(self):
        first = {"base_name":"Primed Quiver", "item_level":82}
        p = plan_item(first | dict(goals=[PRESETS["quiver"][0]], experimental=True))
        self.assertAlmostEqual(steps(p, "scratch")[0]["probability"], 1/97)
        state = replace(import_item(first)[1], rarity="Magic")
        self.assertIn("GlobalProjectileSkillGemLevel1", {m["mod_id"] for m in additions(state, 70)})
        self.assertFalse(additions(replace(state, item_level=69), 70))
        self.assertEqual(FLOORS["Transmutation"], (44,70))
        self.assertEqual(FLOORS["Chaos"], (35,50))
        self.assertFalse(any("Perfect Orb" in o.currency for o in candidates(replace(state, item_level=68))))

    def test_fracturing(self):
        four = item(BOW)
        self.assertTrue(any(o.currency == "Fracturing Orb" for o in candidates(four)))
        three = item(BOW + " (desecrated)")
        self.assertFalse(any(o.currency == "Fracturing Orb" for o in candidates(three)))

    def test_crafted(self):
        raw = "Rarity: Magic\nWarmonger Bow\nItem Level: 82\n15% increased Attack Speed"
        self.assertTrue(any(o.currency == "Greater Essence of Abrasion" for o in candidates(item(raw))))
        self.assertFalse(any("Essence" in o.currency for o in candidates(item(raw + " (crafted)"))))
        # The prefix side is full, so the forced prefix replaces one of its lines.
        forced = [o for o in candidates(item(BOW)) if o.currency == "Perfect Essence of Abrasion"]
        self.assertTrue(forced)
        self.assertEqual({a.affix_type for o in forced for a in o.at_risk}, {"Prefix"})
        self.assertTrue(any(o.currency == "Perfect Essence of Haste" for o in candidates(item(BOW))))

    def test_numeric_goals(self):
        goal = dict(PRESETS["quiver"][0], min_roll=16)
        self.assertIsNone(steps(quiver(goals=[goal], experimental=True), "scratch")[0]["probability"])
        with self.assertRaises(ValueError):
            quiver(goals=[dict(goal, min_roll=17)])
        with self.assertRaises(ValueError):
            quiver(goals=[goal, goal])

    def test_bow_budget(self):
        p = plan_item(dict(text=BOW, goals=PRESETS["bow"], budget=100, finished_price=300))
        self.assertEqual(p["strategies"][0]["status"], "Over budget")
        self.assertTrue(steps(p))
        self.assertTrue(all(not s["risks"] for s in steps(p)))

    def test_advanced_ranges(self):
        raw = "Rarity: Magic\nWarmonger Bow\nItem Level: 82\nAdds 6(4-6) to 11(7-11) Physical Damage"
        self.assertEqual(item(raw).affixes[0].mod_id, "LocalAddedPhysicalDamage2")
        self.assertIsNone(item(PARTIAL.replace("9%", "15%")))
        self.assertIsNone(item(PARTIAL.replace("15%", "15.999%")))
        self.assertIsNone(import_item(dict(text=BOW.replace("1.38","9"*350)))[0]["dps"])


class API(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_public_gates(self):
        with patch.dict(os.environ, DEPLOY_MODE="public", MARKET_ACCESS_MODE="open"):
            for path in ["/api/profit-scan/bow", "/api/profit-putrefaction/quiver"]:
                self.assertEqual(self.client.get(path).status_code, 503)
            self.assertEqual(self.client.post("/api/set-session", json={}).status_code, 403)
            self.assertEqual(self.client.post("/api/price-check/bow", json={}).status_code, 503)
            self.assertEqual(self.client.get("/api/putrefaction/bow").status_code, 422)
            with self.client.get("/") as response:
                self.assertIn("Content-Security-Policy", response.headers)

    def test_request_limits(self):
        self.assertEqual(self.client.post("/api/plan", json=[]).status_code, 400)
        self.assertEqual(self.client.post("/api/plan", json={"text":"a"*65537}).status_code, 413)
        for data in ({"text":None}, {"text":QUIVER,"goals":[]}, {"text":QUIVER,"goals":[9]},
                     {"text":QUIVER, "goals":PRESETS["quiver"],"spent":-1}):
            self.assertEqual(self.client.post("/api/plan", json=data).status_code, 400)

    def test_experiment(self):
        payload = dict(base="quiver", item_level=82, prefixes=["ProjectileSpeed5"], budget=100,
                       prices={"White Base": 1, "Orb of Transmutation":.1})
        self.assertIsNone(self.client.post("/api/solve", json=payload).json["expected_cost"])
        r = self.client.post("/api/solve", json=dict(payload, experimental=True)).json
        self.assertAlmostEqual(r["expected_cost"], 105.7)
        self.assertAlmostEqual(r["distribution"]["within_budget"], 1 - (96/97)**91)
        self.assertAlmostEqual(r["distribution"]["median"], 72.7)
        self.assertAlmostEqual(r["distribution"]["p90"], 244.3)
