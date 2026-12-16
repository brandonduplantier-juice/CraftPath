"""Regression controls for catalog eligibility and exact guided commitments."""
import json
import unittest
from unittest.mock import patch

from app import app, _load_mod_pool
from examples import BOW, PRESETS
from prices import EX, LEAGUE, Market, TTL, quotes
from prices_ninja import normalize


DIV = "Divine Orb"
TRANS = "Orb of Transmutation"
OMEN = "Omen of Sinistral Exaltation"
PHYS = "LocalIncreasedPhysicalDamagePercent1"
QUIVER = dict(text="Rarity: Rare\nQA\nSerrated Quiver\nItem Level: 64\n5% increased Attack Speed",
              goals=[dict(id="DamageWithBows1", status="required")])
FEED = dict(core=dict(primary="exalted", items=[dict(id="exalted", name=EX),
                 dict(id="divine", name=DIV)], rates={}),
            lines=[dict(id="divine", primaryValue=100)])


class APIRepairs(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def post(self, route, payload):
        result = self.client.post("/api/" + route, json=payload)
        self.assertEqual(result.status_code, 200, result.json)
        return result.json

    def mods(self, token):
        data = self.client.get("/api/mods/" + token).json
        return {m["id"]: m for m in data["prefixes"] + data["suffixes"]}

    def test_specific_essence_sources(self):
        bow = self.mods("bow")
        for row, names, tiers in [
            ("LocalAddedPhysicalDamage5", ["Essence of Abrasion", "Greater Essence of Abrasion"],
             ["greater", "normal"]),
            ("LocalAddedPhysicalDamage7", ["Greater Essence of Abrasion"], ["greater"]),
        ]:
            self.assertTrue(bow[row]["essence_ok"])
            self.assertEqual(bow[row]["essence_tiers"], tiers)
            self.assertEqual(bow[row]["essence_sources"], names)
        quiver = self.mods("quiver")
        self.assertEqual(quiver["IncreasedAccuracy7"]["essence_sources"], ["Greater Essence of Battle"])
        self.assertEqual(quiver["IncreasedAccuracy7"]["essence_tiers"], ["greater"])
        self.assertFalse(quiver["DamageWithBows5"]["essence_ok"])
        self.assertEqual(quiver["DamageWithBows5"]["essence_sources"], [])

    def test_same_group_without_matching_side_or_effect(self):
        # Deliberate collisions independent of which effects share groups in this export.
        mods, source = _load_mod_pool("bow")
        target = next(m for m in mods if m.mod_id == "LocalAddedPhysicalDamage1")
        with patch("app._load_mod_pool", return_value=(mods, source)):
            for change in (dict(affix_type="Suffix"), dict(text=["Adds 2 to 4 Cold Damage"])):
                with patch.multiple(target, **change):
                    self.assertFalse(self.mods("bow")[target.mod_id]["essence_ok"])

    def test_lab_requires_confirmed_pool(self):
        lab = dict(experimental=True, item_level=82, prefixes=[PHYS], prices={"White Base": 1, TRANS: 1})
        for token in ("claw", "flail", "one_hand_axe", "two_hand_axe"):
            with self.subTest(token=token), patch("scenario.Solver") as solver:
                result = self.post("solve", dict(lab, base=token))
                self.assertEqual(result["status"], "unsupported")
                self.assertIn("unconfirmed", result["msg"])
                self.assertIsNone(result["expected_cost"])
                self.assertFalse(result.get("steps"))
                solver.assert_not_called()
        result = self.post("solve", dict(lab, base="bow"))
        self.assertTrue(result["steps"])
        self.assertGreater(result["expected_cost"], 0)

    def test_transformed_tag_target_id_and_ordinary_control(self):
        for name, goal, warned in (
            ("Runefather's Grasping Mail", "IncreasedLife1", True),
            ("Runeforged Morning Star", PHYS, True),
            ("Kalguuran Forgehammer", PHYS, True),
            ("Revered Vestments", "IncreasedLife1", True),
            ("Warmonger Bow", PHYS, False),
        ):
            with self.subTest(base=name):
                plan = self.post("plan", dict(base_name=name, item_level=82,
                                              goals=[dict(id=goal, status="required")]))
                self.assertEqual(any("already transformed" in message and "Conversion costs" in message
                                     for message in plan["warnings"]), warned)
                self.assertTrue(any(step["strategy"] == "scratch" for step in plan["steps"]))

    def test_plan_preserves_dps_status_for_each_start(self):
        partial = BOW.replace("Physical Damage: 206-326 (augmented)\n", "")
        plan = self.post("plan", dict(text=BOW, goals=PRESETS["bow"], partial_text=partial))
        self.assertEqual((plan["dps_status"], plan["dps"]["total"]), ("complete", 444.36))
        self.assertEqual(plan["starts"]["partial"]["dps_status"], "partial")
        self.assertIsNone(plan["starts"]["partial"]["dps"]["total"])
        self.assertEqual(plan["starts"]["scratch"]["dps_status"], "unavailable")

    def test_one_tick_affordability_boundaries(self):
        for budget, fits in ((.29999999, False), (.3, True), (.30000001, True)):
            plan = self.post("plan", dict(QUIVER, budget=budget, spent=.1, base_price=.1,
                                          allowed=[TRANS], overrides={TRANS: 1, DIV: 10}))
            scratch = next(s for s in plan["strategies"] if s["id"] == "scratch")
            self.assertEqual(scratch.get("entry_with_step"), .2 if fits else None)
            bundle = self.post("plan", dict(QUIVER, max_attempt=budget, allowed=[OMEN, EX],
                                            overrides={DIV: 10, OMEN: 2}))
            costs = [s["cost"] for s in bundle["steps"] if s["materials"] == [OMEN, EX]]
            self.assertEqual(costs, [.3] if fits else [])

    def test_reject_unsupported_amounts_before_float_rounding(self):
        for key in ("budget", "spent", "max_attempt", "finished_price", "partial_price", "base_price"):
            for value in ("1e-500", "1.00000000000000001", "10000000.00000001"):
                with self.subTest(key=key, value=value):
                    raw = json.dumps(dict(QUIVER, **{key: "VALUE"})).replace('"VALUE"', value)
                    result = self.client.post("/api/plan", data=raw, content_type="application/json")
                    self.assertEqual(result.status_code, 400)
                    self.assertIn("eight decimal places", result.json["error"])
        plan = self.post("plan", dict(QUIVER, budget=10_000_000, spent=.00000001))
        self.assertEqual(plan["remaining"], 9999999.99999999)

    def test_quantize_once_without_free_conversions(self):
        for rate, expected in ((1e-10, None), (9e-9, None), (1e-8, 1e-8), (.123456785, .12345679),
                               (1e12, None)):
            plan = self.post("plan", dict(QUIVER, unit=EX, base_price=1, allowed=[TRANS],
                                          overrides={TRANS: rate}))
            step = next(s for s in plan["steps"] if s["strategy"] == "scratch")
            self.assertEqual(plan["quotes"][TRANS]["value"], expected)
            self.assertEqual((step["cost"], step["conditional"]), (expected, expected is None))
            if expected is None:
                scratch = next(s for s in plan["strategies"] if s["id"] == "scratch")
                self.assertIsNone(scratch["entry_with_step"])

    def test_lab_exact_restart_cycle(self):
        lab = dict(experimental=True, base="quiver", item_level=82, suffixes=["IncreasedAttackSpeed4"],
                   prices={"White Base": .1, TRANS: .1})
        for budget, attempts in ((.29999999, 1), (.3, 2)):
            result = self.post("solve", dict(lab, budget=budget))
            self.assertAlmostEqual(result["distribution"]["within_budget"], 1 - (96/97)**attempts)

    def test_configured_league_and_quote_dependencies(self):
        for identity in (None, LEAGUE):
            feed = dict(FEED, league=identity) if identity else FEED
            snap = Market(lambda *_: feed).read(True)
            self.assertEqual(snap["league"], LEAGUE)
            self.assertEqual(snap["provider_league"], identity)
            q = quotes([TRANS, DIV], {TRANS: 2}, DIV, snap)
            self.assertEqual(q[TRANS]["provider_league"], identity)
            self.assertEqual(q[TRANS]["retrieved_at"], snap["retrieved_at"])
            self.assertEqual(q[TRANS]["rate_sources"], {DIV: snap["source"], TRANS: "manual"})
            self.assertEqual(q[DIV]["value"], 1)
            self.assertIsNone(q[DIV]["retrieved_at"])
            self.assertIsNone(q[DIV]["ex_per_currency"])
            self.assertIsNone(q[DIV]["ex_per_unit"])
            manual = quotes([TRANS], {TRANS: 2, DIV: 100}, DIV, snap)[TRANS]
            self.assertIsNone(manual["retrieved_at"])
            self.assertIsNone(manual["provider_league"])

    def test_contradictory_feed_cannot_replace_or_revalidate_snapshot(self):
        for bad in (dict(FEED, league="Other"), dict(FEED, league=LEAGUE,
                    core=dict(FEED["core"], league="Other"))):
            with self.assertRaises(ValueError):
                normalize(bad)
            now = 1
            responses = iter((dict(FEED, league=LEAGUE), bad))
            market = Market(lambda *_: next(responses), lambda: now)
            old = market.read(True)
            with self.assertRaises(ValueError):
                quotes([EX], unit=DIV, snapshot=dict(old, provider_league="Other"))
            now += TTL
            new = market.read(True)
            self.assertTrue(new["error"])
            self.assertTrue(new["stale"])
            self.assertEqual(new["retrieved_at"], old["retrieved_at"])
            self.assertEqual(new["prices"], {EX: 1})
            self.assertEqual(quotes([EX], {DIV: 100}, DIV, new)[EX]["value"], .01)
