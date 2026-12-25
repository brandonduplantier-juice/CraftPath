"""Small distributions with known answers, independent of market and game data."""
from dataclasses import dataclass, replace
from fractions import Fraction
from math import fsum, inf
from random import Random
from unittest import TestCase

from item_state import ItemState
from probability import Provenance, expected_attempts, hit_probability, prob_within
from solver import FRESH, RESTART, SearchLimit, Solver, State


@dataclass(frozen=True)
class Mod:
    mod_id: str
    group: str
    level: int
    affix_type: str = "Prefix"
    weight: float = 1

    def weight_for(self, base):
        return self.weight


class Essence:
    name = "Perfect Essence of Ice"

    def forced_mod(self, item_class):
        return "cold"


POOL = [Mod("weak", "ice", 1), Mod("cold", "ice", 70), Mod("speed", "speed", 5, "Suffix")]
MAGIC = State("Magic", frozenset())
RARE = State("Rare", frozenset())
PRICES = {"Orb of Transmutation": 2, "White Base": 3}


def model(pool=POOL, goals=("cold",), prices=PRICES, **kwargs):
    return Solver(pool, "quiver", 82, goals, prices, **kwargs)


class SolverTests(TestCase):
    def test_denominator_and_group_block(self):
        sv = model()
        outs = sv._add_outcomes(RARE, 3, 3)
        self.assertEqual(fsum(p for p, _ in outs), 1)
        self.assertAlmostEqual(sum(p for p, s in outs if sv.is_goal(s)), 1 / 3)
        blocked = next(s for p, s in outs if "weak" in s.junk)
        only = sv._add_outcomes(blocked, 2, 3)
        self.assertEqual(len(only), 1)
        self.assertEqual(only[0][1].present, {"weak", "speed"})

    def test_conditional_model_weights(self):
        pool = [replace(POOL[0], weight=2), *POOL[1:]]
        sv = model(pool, provenance=Provenance.USER_SUPPLIED)
        self.assertEqual(sum(p for p, s in sv._add_outcomes(RARE, 3, 3) if sv.is_goal(s)), .25)
        state = ItemState("quiver", 82, "Rare")
        self.assertIsNone(hit_probability(state, pool, "cold"))
        self.assertEqual(hit_probability(state, pool, "cold", provenance="assumed_uniform"), 1/3)
        self.assertEqual(hit_probability(state, pool, "cold", provenance="user_supplied"), .25)
        self.assertIsNone(expected_attempts(None))
        self.assertIsNone(prob_within(None, 5))
        self.assertAlmostEqual(prob_within(1e-17, 1000), 1e-14, delta=1e-26)
        self.assertEqual(prob_within(1, 0), 0)
        with self.assertRaises(ValueError):
            model(pool, provenance=Provenance.ELIGIBILITY_ONLY)

    def test_higher_tier_occupies_a_slot(self):
        sv = model(goals=["weak"])
        high = next(s for _, s in sv._add_outcomes(MAGIC, 1, 1) if "cold" in s.secured)
        self.assertTrue(sv.is_goal(high))
        self.assertEqual(sv._slots(high), (0, 1, 1, 0))
        self.assertTrue(all(len(ns.present) == 2 for _, ns in sv._add_outcomes(high, 1, 1)))
        with self.assertRaises(ValueError):
            sv.actions(replace(high, secured=frozenset({"weak", "cold"})))
        with self.assertRaises(ValueError):
            sv.actions(replace(MAGIC, junk_suf=1))

    def test_rare_caps(self):
        for side in ("Prefix", "Suffix"):
            sv = model([Mod(i, i, 1, side) for i in "abcd"], "a")
            with self.assertRaises(ValueError):
                sv.actions(replace(RARE, secured=frozenset("abcd")))
            full = replace(RARE, secured=frozenset("abc"))
            self.assertEqual(sv._add_outcomes(full, 3, 3), [])

    def test_perfect_essence_no_illegal_or_unprotected_branch(self):
        pool = POOL + [Mod(i, i, 1) for i in "abc"]
        sv = model(pool, essences=[Essence()], item_class="Quiver",
                   essence_prices={Essence.name: 2})

        def essence(s):
            return [o for n, _, o in sv.actions(s) if n.startswith("Essence")]

        s = replace(RARE, secured=frozenset({"a", "b", "c", "speed"}))
        outcomes, = essence(s)  # Prefixes are full, so speed is never the line removed.
        self.assertEqual(len(outcomes), 3)
        self.assertTrue(all("speed" in ns.present for _, ns in outcomes))
        self.assertFalse(essence(RARE))
        self.assertFalse(essence(replace(s, secured=frozenset({"weak"}))))
        self.assertTrue(essence(replace(s, protected=frozenset({"speed"}))))
        self.assertFalse(essence(replace(s, protected=frozenset({"a"}))))
        self.assertFalse(essence(replace(s, crafted=frozenset({"a"}))))
        locked = replace(s, fractured=frozenset({"speed"}))
        outcomes, = essence(locked)
        self.assertAlmostEqual(fsum(p for p, _ in outcomes), 1)
        self.assertEqual(len(outcomes), 3)
        for _, ns in outcomes:
            self.assertEqual(sv._slots(ns)[0], 0)
            self.assertEqual(ns.crafted, {"cold"})
            self.assertIn("speed", ns.present)
        self.assertFalse(essence(replace(locked, protected=frozenset({"b"}))))

    def test_floor_preserves_single_tier_and_rejects_low_item_level(self):
        prices = {"Greater Regal Orb": 1, "Greater Orb of Transmutation": 2,
                  "Perfect Orb of Transmutation": 3, "Perfect Chaos Orb": 4}
        pool = [Mod("mid", "ice", 39), *POOL]
        sv = Solver(pool, "quiver", 59, ["mid"], prices)
        self.assertEqual([name for name, _, _ in sv.actions(FRESH)], ["Greater Orb of Transmutation"])
        self.assertEqual({next(iter(s.present)) for _, s in sv.actions(FRESH)[0][2]}, {"mid", "speed"})
        self.assertTrue(any(n == "Perfect Chaos Orb" for n, _, _ in
                            sv.actions(replace(RARE, secured=frozenset({"mid"})))))
        sv = model(pool, prices=prices)
        regal = sv.actions(MAGIC)[0][2]
        self.assertEqual({next(iter(s.present)) for _, s in regal}, {"speed", "mid", "cold"})
        perfect = next(o for n, _, o in sv.actions(FRESH) if n.startswith("Perfect"))
        self.assertEqual({next(iter(s.present)) for _, s in perfect}, {"speed", "cold"})

    def test_restarts_exact_fraction_and_independent_monte_carlo(self):
        # Enumerate the three equiprobable branches independently of Solver.
        p = sum(Fraction(1, 3) for i in ("weak", "cold", "speed") if i == "cold")
        reference = (2 + (1 - p) * 3) / p
        sv = model()
        values, policy = sv.solve(FRESH)
        self.assertAlmostEqual(values[FRESH], float(reference))
        self.assertTrue(all(v >= 0 for v in values.values()))
        self.assertEqual(policy[FRESH], "Orb of Transmutation")
        rng = Random(283)
        spent = 0
        for _ in range(40000):
            spent += 2
            while rng.randrange(3) != 1:
                spent += 5
        self.assertAlmostEqual(spent / 40000, values[FRESH], delta=.2)

    def test_unreachable_including_positive_mass_dead_end(self):
        for prices in ({}, {"Orb of Transmutation": 1}):
            values, policy = model(prices=prices).solve(FRESH)
            self.assertEqual(values[FRESH], inf)
            self.assertNotIn(FRESH, policy)
        with self.assertRaises(ValueError):
            model(prices={"White Base": -2})

    def test_cheap_closed_cycle_does_not_poison_policy(self):
        # Cheap A->B->A was incorrectly accepted as a proper starting policy.
        sv = model()
        goal = replace(MAGIC, secured=frozenset({"cold"}))
        graph = {
            FRESH: [("cycle", .1, [(1., MAGIC)]), ("finish", 5., [(1., goal)])],
            MAGIC: [("cycle back", .1, [(1., FRESH)]), ("finish", 2., [(.5, goal), (.5, MAGIC)])],
        }
        sv.actions = graph.get
        E, p = sv.solve(FRESH)
        self.assertEqual(p[MAGIC], "finish")
        self.assertAlmostEqual(E[FRESH], 4.1)
        self.assertEqual(E[goal], 0)
        graph[MAGIC] = [("cycle back", .1, [(1., FRESH)])]
        graph[FRESH] = graph[FRESH][:1]
        self.assertEqual(sv.solve(FRESH)[0][FRESH], inf)

    def test_invalid_mass_and_limits(self):
        for kwargs in ({"max_iter": 0}, {"time_budget": 0}, {"max_states": 1},
                       {"cancelled": lambda: True}, {"max_transitions": 1}):
            sv = model()
            with self.assertRaises(SearchLimit):
                sv.solve(FRESH, **kwargs)
            self.assertFalse(sv.converged)
        sv = model()
        sv.actions = lambda s: [("bad", 1, [(.9, MAGIC)])]
        with self.assertRaises(ValueError):
            sv.solve(FRESH)

    def test_magic_miss_recovers_only_if_forced_group_is_free(self):
        pool = POOL + [Mod(i, i, 1) for i in "abcdefg"]
        ice = Essence()
        ice.name = "Essence of Ice"
        sv = model(pool, essences=[ice], item_class="Quiver", essence_prices={ice.name: 1})
        E, policy = sv.solve(FRESH)
        # 1/10 direct hit, 1/10 blocked, 8/10 deterministic essence finish
        self.assertAlmostEqual(E[FRESH], (2 + .1 * 3 + .8 * 1) / .9)
        for s in policy:
            if "weak" in s.junk:
                self.assertEqual(policy[s], RESTART)
            elif s.junk:
                self.assertEqual(policy[s], "Essence: Essence of Ice")

    def test_large_pool_restricted_policy(self):
        pool = POOL + [Mod(i, i, 1) for i in "abcdefg"]
        sv = model(pool)
        progress = []
        E, policy = sv.solve(FRESH, progress=lambda *args: progress.append(args))
        self.assertTrue(progress and sv.converged and sv.restricted)
        self.assertAlmostEqual(E[FRESH], 47)
        self.assertTrue(all(policy[s] == RESTART for s in E if s.junk))

    def test_restricted_policy_matches_uncompressed_weighted_enumeration(self):
        # Enumerate all complete one-base paths with exact rational mass.
        pool = [Mod("cold", "ice", 10), Mod("higher", "ice", 20, weight=2),
                Mod("weak", "ice", 1), Mod("speed", "speed", 1, "Suffix", 3),
                Mod("faster", "speed", 10, "Suffix")]
        pool.extend(Mod(i, i, 1, "Prefix" if i < "d" else "Suffix") for i in "abcdef")
        hits = {"cold", "higher", "speed", "faster"}
        success, spend = Fraction(0), Fraction(10)
        for first in pool:
            p = Fraction(first.weight, sum(m.weight for m in pool))
            if first.mod_id not in hits:
                spend += p * 5
                continue
            spend += p * Fraction(1, 100)
            rest = [m for m in pool if m.affix_type != first.affix_type]
            for second in rest:
                pq = p * Fraction(second.weight, sum(m.weight for m in rest))
                if second.mod_id in hits:
                    success += pq
                else:
                    spend += pq * 5
        prices = {"Orb of Transmutation": 10, "Orb of Augmentation": .01, "White Base": 5}
        sv = model(pool, ("cold", "speed"), prices, provenance="user_supplied")
        E, policy = sv.solve(FRESH)
        self.assertTrue(sv.restricted)
        self.assertAlmostEqual(E[FRESH], float(spend / success))
        self.assertEqual(policy[FRESH], "Orb of Transmutation")

    def test_rejects_unstable_hitting_time_instead_of_reporting_a_cost(self):
        sv = model()
        goal = replace(MAGIC, secured=frozenset({"cold"}))
        sv.actions = lambda s: [("almost closed", 1., [(1e-12, goal), (1 - 1e-12, s)])]
        with self.assertRaisesRegex(SearchLimit, "Numerically unstable"):
            sv.solve(FRESH)
        self.assertFalse(sv.converged)

    def test_multi_add_chaos_and_removal_distributions(self):
        pool = POOL + [Mod("light", "light", 1, "Suffix"), Mod("third", "third", 1)]
        sv = model(pool, prices={"Orb of Alchemy": 1, "Chaos Orb": 2, "Exalted Orb": 1,
                                 "Omen of Greater Exaltation": 1, "Orb of Annulment": 2})
        states = [FRESH, replace(RARE, secured=frozenset({"speed"}))]
        actions = [a for s in states for a in sv.actions(s)]
        self.assertEqual(len(actions), 5)
        for name, _, outs in actions:
            self.assertAlmostEqual(fsum(p for p, _ in outs), 1)
            for _, ns in outs:
                sv._slots(ns)
                if name == "Orb of Alchemy":
                    self.assertEqual(len(ns.present), 4)
                if name == "Chaos Orb":
                    self.assertEqual(len(ns.present), 1)
