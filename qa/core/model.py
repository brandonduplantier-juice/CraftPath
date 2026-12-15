"""Synthetic outcomes. Independent exact enumeration and sampling do not call Solver."""
import math
import random
from collections import defaultdict
from fractions import Fraction
from types import SimpleNamespace

from solver import Solver, State, FRESH, SearchLimit

# id, group, side, required level, mass. Only hit qualifies in A.
ROWS = [("hit", "A", "Prefix", 20, 2), ("low", "A", "Prefix", 1, 3),
        ("b", "B", "Suffix", 1, 5), ("c", "C", "Suffix", 1, 4),
        ("d", "D", "Prefix", 1, 2), ("e", "E", "Suffix", 1, 1)]
TRANS = "Orb of Transmutation"
RETRY = {TRANS: 2, "White Base": 3}


def build(rows=ROWS[:3], prices=RETRY, wanted=("hit",), uniform=False):
    mods = [SimpleNamespace(mod_id=k, group=g, affix_type=side, level=l,
                            weight_for=lambda _, w=w: w) for k, g, side, l, w in rows]
    return Solver(mods, "fixture", 82, wanted, prices,
                  provenance="assumed_uniform" if uniform else "user_supplied")


def outcomes(sv, state, action):
    out = next(o for name, cost, o in sv.actions(state) if name == action)
    return {",".join(sorted(s.present)): p for p, s in out}


def draws():
    return outcomes(build(), FRESH, TRANS)


def exact(remaining, chosen=(), p=Fraction(1)):
    if not remaining:
        yield ",".join(sorted(r[0] for r in chosen)), p
        return
    available = [r for r in ROWS if not any(c[1] == r[1] for c in chosen)
                 and sum(c[2] == r[2] for c in chosen) < 3]
    for r in available:
        yield from exact(remaining-1, chosen+(r,), p * Fraction(r[-1], sum(x[-1] for x in available)))


def run(check):
    def verify(case, expected, actual, **kwargs):
        check("model", case, expected, actual, **kwargs)

    def compare(case, expected, actual):
        verify(case, {k: round(float(v), 12) for k, v in expected.items()},
               {k: round(v, 12) for k, v in actual.items()})
        verify(case+"-mass", 1., round(sum(actual.values()), 12))

    compare("weighted", {"hit": .2, "low": .3, "b": .5}, draws())
    compare("uniform", dict.fromkeys(["hit", "low", "b"], 1/3),
            outcomes(build(uniform=True), FRESH, TRANS))
    occupied = State("Rare", frozenset(), 1, 1, frozenset(["low", "b"]))
    initial = State("Rare", frozenset())
    costs = {"Orb of Alchemy": 4, "Exalted Orb": 1, "Omen of Greater Exaltation": 2,
             "Orb of Annulment": 1, "Chaos Orb": 1}
    sv = build(ROWS, costs)
    compare("blocked", {"b,c,low": 4/7, "b,d,low": 2/7, "b,e,low": 1/7},
            outcomes(sv, occupied, "Exalted Orb"))
    full_suffix = State("Rare", frozenset(), 0, 3, frozenset("bce"))
    compare("occupancy", {"b,c,e,hit": 2/7, "b,c,e,low": 3/7, "b,c,d,e": 2/7},
            outcomes(sv, full_suffix, "Exalted Orb"))
    compare("annul", {"b": .5, "low": .5}, outcomes(sv, occupied, "Orb of Annulment"))
    # Aggregate outcomes via distinct removal branches, including both ways to restore original.
    expected = defaultdict(float)
    for key, probs in [("b", {"hit": 2, "low": 3, "c": 4, "d": 2, "e": 1}),
                       ("low", {"b": 5, "c": 4, "d": 2, "e": 1})]:
        for k, w in probs.items():
            expected[",".join(sorted([key, k]))] += w/24
    # actions can aggregate multiple paths to one state
    compare("replace", expected, outcomes(sv, occupied, "Chaos Orb"))
    for n, label, start in [(2, "Exalted Orb + Omen of Greater Exaltation", initial),
                            (4, "Orb of Alchemy", FRESH)]:
        expected = defaultdict(Fraction)
        for k, value in exact(n):
            expected[k] += value
        compare(f"draw{n}", expected, outcomes(sv, start, label))
    for tag, prices, wanted, expected in [
            ("retry", RETRY, ("hit",), 22.), ("dead-end", {TRANS: 2}, ("hit",), "infinite"),
            ("closed", RETRY, ("hit", "b"), "infinite"), ("no-action", {}, ("hit",), "infinite")]:
        solver = build(prices=prices, wanted=wanted)
        values, policy = solver.solve(FRESH)
        observed = values[FRESH]
        verify(tag, expected, round(observed, 9) if math.isfinite(observed) else "infinite")
        if tag == "retry":
            verify("proper", [TRANS, "Restart (fresh base)", "Restart (fresh base)"],
                   [policy[FRESH]] + [policy[s] for p, s in solver.actions(FRESH)[0][2] if "hit" not in s.present])
            verify("nonnegative", True, all(math.isfinite(v) and v >= 0 for v in values.values()))
    # Geometric draws, full cost = 5N-3. E=22, Var=500. Preselected 5-SE tolerance.
    random_source = random.Random(12152026)
    samples = 100000
    total = hits = 0
    for _ in range(samples):
        first = random_source.randrange(10)
        hits += first < 2
        total += 2
        while first >= 2:
            total += 5
            first = random_source.randrange(10)
    mean, se = total / samples, math.sqrt(500/samples)
    verify("simulation", True, abs(mean-22) < 5*se and abs(hits/samples-.2) < 5*math.sqrt(.16/samples),
           evidence=dict(seed=12152026, n=samples, mean=mean, observed_first_hit=hits/samples,
                         cost_se=se, approximate_95pct=[mean-1.96*se, mean+1.96*se]))
    for name, settings, token in [("timeout", {"time_budget": 0}, "time budget"),
                                  ("states", {"max_states": 1}, "State limit"),
                                  ("cancel", {"cancelled": lambda: True}, "cancelled"),
                                  ("iterations", {"max_iter": 0}, "converge"),
                                  ("transitions", {"max_transitions": 1}, "Transition limit"),
                                  ("instability", {}, "unstable")]:
        engine = build([(*ROWS[0][:4], 1e-11), ROWS[1]]) if name == "instability" else build()
        reason = ""
        try:
            engine.solve(FRESH, **settings)
        except SearchLimit as e:
            reason = str(e)
        verify(name, True, token in reason and not engine.converged, evidence=reason)
    for value in (0, -1, math.nan, math.inf):
        try:
            build(prices={TRANS: value}).solve(FRESH)
            rejected = False
        except ValueError:
            rejected = True
        verify("cost-"+str(value), True, rejected)
    large = ROWS + [(k, k, "Prefix", 1, 1) for k in "fgh"]
    verify("restricted", [False, True], [build(large[:-1]).restricted, build(large).restricted])
