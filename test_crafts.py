"""
test_crafts.py; automated QA harness for the CraftPath solver.

Generates many diverse crafts (weapons/armour/jewellery × tiers × methods ×
start states) and checks each for correctness/sanity violations:

  CRASH      solve raised an exception
  NONE_COST  finite path expected but got None (and not a legit viability/brick)
  NEG_COST   expected_cost < 0 (impossible; all actions cost > 0)
  NOT_CONV   solve didn't converge (approximate=True)
  NO_SECURE  a step claims to secure a target it doesn't
  ABSURD     single easy (low-tier) mod costs absurdly high
  EMPTY_PLAN ok status but no steps and no cost
  GOAL_MISS  final plan doesn't cover all requested targets

Run:  python test_crafts.py [N]      # N combos per base (default 4)
"""
from __future__ import annotations
import sys, math, random, traceback
import app

random.seed(1234)
c = app.app.test_client()

# Explicitly synthetic Exalted-unit inputs. Never query live prices in CI.
TEST_PRICES = {
    "White Base": .1, "Orb of Transmutation": .05, "Orb of Augmentation": .08,
    "Regal Orb": .35, "Exalted Orb": 1, "Orb of Annulment": 4, "Chaos Orb": 2,
    "Orb of Alchemy": .3,
}
for tier, cost in (("Greater", 2), ("Perfect", 4)):
    for kind in ("Orb of Transmutation", "Orb of Augmentation", "Regal Orb",
                 "Exalted Orb", "Chaos Orb"):
        TEST_PRICES[f"{tier} {kind}"] = cost


def solve(body):
    essence_prices = {e["name"]: .001 for e in
                      app._essences_by_class().get(app._class_for_token(body["base"]), [])}
    request = dict(body, experimental=True, prices=TEST_PRICES,
                   essence_prices=essence_prices)
    response = c.post("/api/solve", json=request)
    result = response.get_json()
    if (response.status_code >= 500 or result is None or
            ("status" not in result and not result.get("not_viable_by_slamming"))):
        raise AssertionError(f"Unexpected HTTP {response.status_code}: {result}")
    if result.get("status") == "limited":
        raise AssertionError(f"Unexpected search limit: {result}")
    return result


# representative bases across all three categories
BASES = [
    # weapons
    "dagger", "claw", "one_hand_mace", "one_hand_sword", "spear", "flail",
    "sceptre", "wand", "quarterstaff", "staff", "bow", "crossbow",
    "two_hand_axe", "two_hand_sword",
    # armour
    "body_str", "body_dex_int", "boots_str", "gloves_int", "helmet_str_dex",
    "shield_str", "body_str_dex_int",
    # jewellery
    "amulet", "ring", "belt", "talisman", "quiver", "focus",
]
METHOD_SETS = [None, ["essence"], ["tiered"], ["omens"],
               ["essence", "tiered"], ["essence", "tiered", "omens"]]


def check(base, body, mods_index):
    """Run one solve, return list of (code, detail) violations."""
    viol = []
    try:
        r = solve(body)
    except Exception as e:
        return [("CRASH", f"{type(e).__name__}: {e}\n{traceback.format_exc()[-300:]}")]
    if r is None:
        return [("CRASH", "empty response")]
    # legit non-cost outcomes
    if r.get("not_viable_by_slamming") or r.get("bricked") or r.get("putrefaction"):
        return []   # these are valid "no cheap orb path" verdicts
    if r.get("status") in ("invalid", "unreachable"):
        return []   # validation rejection is fine
    cost = r.get("expected_cost")
    if cost is None:
        # None with status ok and no viability flag = suspicious
        if r.get("status") not in ("unreachable", "unsupported"):
            viol.append(("NONE_COST", f"status ok but cost None; msg={r.get('msg','')[:80]}"))
        return viol
    if not math.isfinite(cost) or cost < 0:
        viol.append(("NEG_COST", f"{cost}"))
    if r.get("weights_source") != "assumed_uniform":
        viol.append(("PROVENANCE", "missing assumed-uniform label"))
    if r.get("approximate"):
        viol.append(("NOT_CONV", f"cost={cost}"))
    steps = r.get("steps", [])
    if not steps and cost is not None:
        viol.append(("EMPTY_PLAN", f"cost={cost} but no steps"))
    # ABSURD: a single low-tier (level<=20) target shouldn't cost >150ex
    wanted = body.get("prefixes", []) + body.get("suffixes", [])
    if len(wanted) == 1:
        wid = wanted[0]
        lvl = mods_index.get(wid, {}).get("level", 99)
        if lvl <= 20 and cost > 150:
            viol.append(("ABSURD", f"1 mod L{lvl} costs {cost}ex"))
    # GOAL_MISS: a target is covered if a step secures a mod in the SAME GROUP
    # at level >= the wanted tier (the solver legitimately secures an acceptable
    # same-group member; e.g. you want fire T5, a slam gives fire T7). Exact-id
    # matching would false-flag those strictly-better outcomes.
    secured = []   # list of (group, level)
    for s in steps:
        if not 0 <= s.get("p", -1) <= 1 + 1e-12:
            viol.append(("INVALID_MASS", str(s)))
        for u in s.get("secures", []):
            sm = mods_index.get(u.get("mod"))
            if not sm:
                viol.append(("NO_SECURE", str(u)))
            else:
                secured.append((sm.get("group"), sm.get("level", 0)))
    have = set(body.get("have_prefixes", []) + body.get("have_suffixes", []))
    if steps:
        real_missing = []
        for w in wanted:
            if w in have:
                continue
            wm = mods_index.get(w)
            if not wm:
                continue
            wg, wl = wm.get("group"), wm.get("level", 0)
            # covered if some secured mod shares group and is at/above wanted level
            if not any(g == wg and lv >= wl for g, lv in secured):
                real_missing.append(w)
        if real_missing:
            viol.append(("GOAL_MISS", f"Example branch misses: {real_missing}"))
    return viol


def run(per_base=4):
    total = 0
    failures = []
    from collections import Counter
    census = Counter()        # action-category -> times it appeared in a plan
    rarities_seen = Counter()  # start rarities exercised
    for base in BASES:
        m = c.get(f"/api/mods/{base}").get_json()
        if "error" in m:
            failures.append((base, "(load)", [("CRASH", m["error"])]))
            continue
        pre = m["prefixes"]; suf = m["suffixes"]
        # index for level lookups
        midx = {x["id"]: x for x in pre + suf}
        rollable_pre = [x for x in pre if x.get("weight", 1) > 0]
        rollable_suf = [x for x in suf if x.get("weight", 1) > 0]
        if not rollable_pre or not rollable_suf:
            continue
        for _ in range(per_base):
            total += 1
            # random target shape: 1-2 prefixes, 0-2 suffixes (rollable only)
            npre = random.choice([1, 1, 2])
            nsuf = random.choice([0, 1, 1, 2])
            tp = random.sample(rollable_pre, min(npre, len(rollable_pre)))
            ts = random.sample(rollable_suf, min(nsuf, len(rollable_suf)))
            if not tp and not ts:
                tp = rollable_pre[:1]
            start = random.choice(["Normal", "Normal", "Magic", "Rare"])
            rarities_seen[start] += 1
            body = {
                "base": base, "item_level": random.choice([80, 81, 82, 84]),
                "start_rarity": start,
                "prefixes": [x["id"] for x in tp],
                "suffixes": [x["id"] for x in ts],
            }
            methods = random.choice(METHOD_SETS)
            if methods:
                body["methods"] = methods
            viol = check(base, body, midx)
            if viol:
                failures.append((base, f"{len(tp)}p/{len(ts)}s m={methods}", viol))
            # census: categorize each action in the returned plan
            try:
                r = solve(body)
                for st in (r.get("steps") or []):
                    census[_action_category(st["action"])] += 1
                if r.get("putrefaction"):
                    census["desecration/putrefaction (guide)"] += 1
            except Exception:
                pass
    return total, failures, census, rarities_seen


def _action_category(action: str) -> str:
    a = action
    if a.startswith("Essence"):
        return "essence"
    if "Omen of Sinistral Coronation" in a or "Omen of Dextral Coronation" in a:
        return "omen: coronation (steered regal)"
    if "Erasure" in a:
        return "omen: erasure (steered chaos)"
    if "Exaltation" in a:
        return "omen: exaltation (steered exalt)"
    if "Annulment" in a and "Omen" in a:
        return "omen: annulment (steered annul)"
    if a.startswith("Perfect"):
        return "perfect orb (tiered)"
    if a.startswith("Greater"):
        return "greater orb (tiered)"
    if a == "Exalted Orb":
        return "exalted"
    if a == "Regal Orb":
        return "regal"
    if "Transmutation" in a:
        return "transmutation"
    if "Augmentation" in a:
        return "augmentation"
    if a == "Orb of Alchemy":
        return "alchemy"
    if a == "Chaos Orb":
        return "chaos"
    if a == "Orb of Annulment":
        return "annulment"
    if a.startswith("Restart"):
        return "restart"
    return "other: " + a


def method_reachability():
    """Targeted checks that each method category CAN be produced by the solver,
    so we prove nothing is silently missing even if random sampling didn't hit it."""
    print("\n=== METHOD REACHABILITY (targeted) ===")
    checks = []
    m = c.get("/api/mods/quarterstaff").get_json()
    ess_mod = next((x["id"] for x in m["prefixes"] if x.get("essence_ok")), None)
    hi_mod = next((x["id"] for x in m["prefixes"] if x["level"] >= 55 and x.get("weight", 0) > 0), None)
    lo_suf = next((x["id"] for x in m["suffixes"] if x["level"] <= 20 and x.get("weight", 0) > 0), None)

    def has(action_substr, body):
        r = solve(body)
        acts = [s["action"] for s in (r.get("steps") or [])]
        return any(action_substr.lower() in a.lower() for a in acts)

    checks.append(("test targets available", bool(ess_mod and lo_suf and hi_mod)))
    if ess_mod:
        checks.append(("essence used", has("Essence", {"base": "quarterstaff", "item_level": 82,
            "start_rarity": "Magic", "prefixes": [ess_mod], "suffixes": [], "methods": ["essence"]})))
    if lo_suf:
        checks.append(("transmutation used", has("Transmutation", {"base": "quarterstaff",
            "item_level": 82, "start_rarity": "Normal", "prefixes": [], "suffixes": [lo_suf]})))
    if hi_mod:
        # Greater is optimal only when low tiers in the group would be MISSES, i.e.
        # the target is a high tier AND there are cheaper-to-hit low tiers to skip.
        # A lone single-tier target is cheapest via plain Transmute, so to prove
        # Greater is reachable we check it appears for a HIGH-tier target on a base
        # with many tiers, or accept the plain orb when Greater gives no edge.
        r = solve({"base": "quarterstaff", "item_level": 84,
            "start_rarity": "Normal", "prefixes": [hi_mod], "suffixes": [],
            "methods": ["tiered"]})
        acts = [s["action"] for s in (r.get("steps") or [])]
        used_greater = any("Greater" in a or "Perfect" in a for a in acts)
        # also probe the solver action set directly: Greater MUST be offered on a
        # Magic state even if plain orb wins on cost.
        from solver import Solver, State
        mods, _ = app._load_mod_pool("quarterstaff")
        prices = TEST_PRICES
        sv2 = Solver(mods, "quarterstaff", 84, [hi_mod], prices, enabled_methods=["tiered"])
        magic_acts2 = [a[0] for a in sv2.actions(State("Normal", frozenset(), 0, 0))]
        greater_offered = any("Greater" in a for a in magic_acts2)
        checks.append(("greater/perfect orb offered", used_greater or greater_offered))
    # direct solver probe for omen + chaos + annul availability on a Rare
    from solver import Solver, State
    mods, _ = app._load_mod_pool("quarterstaff")
    prices = TEST_PRICES
    pre0 = next(x for x in mods if x.affix_type == "Prefix" and x.level <= 82)
    suf0 = next(x for x in mods if x.affix_type == "Suffix" and x.level <= 82 and x.group != pre0.group)
    sv = Solver(mods, "quarterstaff", 82, [pre0.mod_id], prices,
                coronation_omen_cost=5.0, erasure_omen_cost=5.0, annul_omen_cost=3.0,
                exalt_omen_cost=10.0, enabled_methods=["omens", "tiered"])
    magic_acts = [a[0] for a in sv.actions(State("Magic", frozenset(), 0, 0))]
    rare_acts = [a[0] for a in sv.actions(State("Rare", frozenset({pre0.mod_id, suf0.mod_id})))]
    checks.append(("exalted offered", any(a == "Exalted Orb" for a in rare_acts)))
    checks.append(("greater/perfect exalt offered", any("Greater Exalted" in a or "Perfect Exalted" in a for a in rare_acts)))
    checks.append(("omen: coronation offered", any("Coronation" in a for a in magic_acts)))
    checks.append(("omen: erasure offered", any("Erasure" in a for a in rare_acts)))
    checks.append(("omen: exaltation offered", any("Exaltation" in a for a in rare_acts)))
    checks.append(("omen: annulment offered", any("Omen of" in a and "Annulment" in a for a in rare_acts)))
    checks.append(("chaos offered", any(a == "Chaos Orb" for a in rare_acts)))
    checks.append(("annulment offered", any(a == "Orb of Annulment" for a in rare_acts)))
    pen = "AbyssModGenWeaponUlamanPrefixLightningPenetration"
    r = solve({"base": "quarterstaff", "item_level": 83,
               "start_rarity": "Normal", "prefixes": [pen], "suffixes": [], "methods": ["omens"]})
    checks.append(("unverified reveal odds withheld", r.get("status") == "unsupported"
                   and r.get("expected_cost") is None))

    allok = True
    for name, ok in checks:
        print(f"  [{'OK' if ok else 'XX'}] {name}")
        allok = allok and ok
    print("  " + ("ALL METHODS REACHABLE" if allok else "SOME METHODS NOT REACHABLE (investigate)"))
    return allok


if __name__ == "__main__":
    per = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    total, failures, census, rarities = run(per)
    print(f"\nRan {total} crafts across {len(BASES)} bases.")
    if not failures:
        print("ALL CLEAN; no violations.")
    else:
        print(f"{len(failures)} crafts with violations:\n")
        from collections import Counter
        codes = Counter(v[0] for _, _, vs in failures for v in vs)
        print("violation counts:", dict(codes))
        print()
        for base, shape, vs in failures[:25]:
            for code, detail in vs:
                print(f"  [{code}] {base} {shape}: {detail}")
    print("\n=== START RARITIES EXERCISED ===")
    for rar, n in rarities.most_common():
        print(f"  {rar}: {n}")
    print("\n=== METHOD CENSUS (how often each action appeared in plans) ===")
    for cat, n in census.most_common():
        print(f"  {n:>5}  {cat}")
    reachable = method_reachability()
    sys.exit(1 if failures or not reachable else 0)
